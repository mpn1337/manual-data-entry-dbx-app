"""Prototype CSS for column styling variants."""

# This CSS is injected into app.css for the prototype only. Each variant has distinct styling.
# After the user picks a winner, copy the winning variant's CSS into app.css and delete this file.

PROTOTYPE_CSS = """
/* ========== VARIANT A: Icon badges + subtle background ========== */
.cell-business-key {
  background: #eaf2ff;
  color: var(--ink);
}
.header-business-key {
  background: #d4e5ff;
  color: #0052cc;
  font-weight: 600;
  position: relative;
}
.header-business-key::after {
  content: "🔑";
  margin-left: 4px;
  font-size: 12px;
}

/* ========== VARIANT B: Header background color-coding ========== */
.header-business-key-v2 {
  background: #d4e5ff;
  color: #0052cc;
  font-weight: 600;
}
.header-business-key-v2 ~ .cell-editable {
  background: #fff;
}
.managed-header-v2 {
  background: #e8ebef;
  color: #5f6b78;
  font-style: italic;
}
.managed-header-v2 ~ .managed-cell {
  background: #f6f7f9;
  color: #5f6b78;
}

/* ========== VARIANT C: Border + accent lines ========== */
.cell-business-key-v3 {
  border-left: 3px solid #0052cc;
  padding-left: calc(var(--ag-cell-horizontal-padding) - 1px);
}
.header-business-key-v3 {
  border-left: 3px solid #0052cc;
  color: #0052cc;
  font-weight: 600;
  padding-left: calc(var(--ag-cell-horizontal-padding) - 1px);
}
.managed-cell-v3 {
  background: #f6f7f9;
  color: #5f6b78;
  border-right: 2px solid #d8dfe6;
}
.managed-header-v3 {
  background: #f6f7f9;
  color: #7d8b9a;
  font-style: italic;
  border-right: 2px solid #d8dfe6;
}

/* ========== PROTOTYPE SWITCHER UI ========== */
.prototype-switcher {
  position: fixed;
  bottom: 20px;
  left: 50%;
  transform: translateX(-50%);
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 16px;
  background: #1f2933;
  color: #fff;
  border-radius: 24px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
  font-size: 12px;
  font-weight: 500;
  z-index: 1000;
}
.prototype-switcher button {
  background: rgba(255, 255, 255, 0.2);
  border: none;
  color: #fff;
  cursor: pointer;
  font-size: 16px;
  padding: 4px 8px;
  border-radius: 4px;
  transition: background 0.2s;
}
.prototype-switcher button:hover {
  background: rgba(255, 255, 255, 0.3);
}
.prototype-switcher .variant-label {
  color: #a0aec0;
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
"""
