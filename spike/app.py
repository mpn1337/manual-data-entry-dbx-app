"""SPIKE (issue #1) - throwaway. Probes whether a Databricks App can connect to Lakebase as a
Postgres group role using the signed-in user's own token (ADR 0002).

GET /probe?mode=forwarded   forwarded x-forwarded-access-token used directly as the Postgres password
GET /probe?mode=exchange    token exchanged via the Databricks SDK generate_database_credential (as the user)
GET /probe?role=<role>      override the Postgres role to connect as (default: env SPIKE_GROUP_ROLE)
"""

import os
import sys

import psycopg
from dash import Dash, html
from flask import jsonify, request

app = Dash(__name__)
app.layout = html.Div([html.H3("Lakebase OBO spike"), html.A("Run /probe", href="/probe")])
server = app.server


def direct_host() -> str:
    # Group roles can't use the PgBouncer pooler, so strip "-pooler" from the host.
    return os.environ["PGHOST"].replace("-pooler", "")


def password_for(mode: str, token: str) -> str:
    if mode == "forwarded":
        return token
    from databricks.sdk import WorkspaceClient

    w = WorkspaceClient(host=os.environ["DATABRICKS_HOST"], token=token, auth_type="pat")
    # UNVERIFIED signature: adjust to the SDK version actually installed.
    cred = w.postgres.generate_database_credential(endpoint=os.environ["SPIKE_ENDPOINT"])
    return cred.token


@server.route("/probe")
def probe():
    mode = request.args.get("mode", "forwarded")
    role = request.args.get("role", os.environ.get("SPIKE_GROUP_ROLE", ""))
    token = request.headers.get("x-forwarded-access-token")
    email = request.headers.get("x-forwarded-email")
    result = {"python": sys.version, "mode": mode, "role": role, "email": email,
              "has_user_token": bool(token), "steps": {}}
    if not token:
        result["error"] = "No x-forwarded-access-token: is user authorization (postgres scope) enabled?"
        return jsonify(result), 400
    try:
        with psycopg.connect(host=direct_host(), port=os.environ.get("PGPORT", "5432"),
                             dbname=os.environ["PGDATABASE"], user=role,
                             password=password_for(mode, token), sslmode="require",
                             connect_timeout=10) as conn:
            result["steps"]["connected"] = True
            with conn.transaction():
                conn.execute("SELECT set_config('app.user', %s, true)", (email,))
                result["steps"]["current_user"] = conn.execute("SELECT current_user").fetchone()[0]
                # The trigger on spike.probe must record coalesce(app.user, current_user)
                row = conn.execute(
                    "INSERT INTO spike.probe (note) VALUES ('probe') RETURNING changed_by").fetchone()
                result["steps"]["trigger_changed_by"] = row[0]
                conn.execute("DELETE FROM spike.probe")
    except Exception as e:  # noqa: BLE001 - spike: report everything
        result["error"] = f"{type(e).__name__}: {e}"
        return jsonify(result), 500
    return jsonify(result)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("DATABRICKS_APP_PORT", 8050)))
