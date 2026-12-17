import { useState } from "react";
import { csrfHeaders, errorMessage, request } from "./api.js";

export default function TriggerEditorModal({ trigger, onClose, onSaved }) {
  const [key, setKey] = useState(trigger?.key || "");
  const [name, setName] = useState(trigger?.name || "");
  const [description, setDescription] = useState(trigger?.description || "");
  const [active, setActive] = useState(trigger?.is_active ?? true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const saved = await request(
        trigger ? `/api/admin/triggers/${trigger.id}/` : "/api/admin/triggers/",
        {
          method: trigger ? "PATCH" : "POST",
          headers: csrfHeaders(),
          body: JSON.stringify({ key, name, description, is_active: active }),
        },
      );
      onSaved(saved, trigger ? "Trigger changes saved." : "Trigger created.");
    } catch (saveError) {
      setError(errorMessage(saveError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section className="modal-card trigger-modal" role="dialog" aria-modal="true" aria-labelledby="trigger-modal-title">
        <div className="modal-heading">
          <div>
            <p className="eyebrow">Trigger settings</p>
            <h2 id="trigger-modal-title">{trigger ? "Edit trigger" : "Add a trigger"}</h2>
            <p className="muted">A trigger is a website event that can start channel notifications.</p>
          </div>
          <button type="button" className="icon-button" aria-label="Close dialog" onClick={onClose}>×</button>
        </div>
        <form className="form-stack" onSubmit={submit}>
          <label className="field-label">
            Event key
            <span className="field-hint">Lowercase letters, numbers and underscores; begin with a letter.</span>
            <input value={key} onChange={(event) => setKey(event.target.value)} pattern="[a-z][a-z0-9_]*" maxLength="80" placeholder="password_reset" required disabled={Boolean(trigger)} />
          </label>
          <label className="field-label">Display name<input value={name} onChange={(event) => setName(event.target.value)} maxLength="120" placeholder="Password reset" required /></label>
          <label className="field-label">Description<textarea value={description} onChange={(event) => setDescription(event.target.value)} rows="3" /></label>
          <label className="toggle-line">
            <input type="checkbox" checked={active} onChange={(event) => setActive(event.target.checked)} />
            <span><strong>Trigger active</strong><small>Inactive triggers are ignored when website events fire.</small></span>
          </label>
          {error && <p className="notice notice-error" role="alert">{error}</p>}
          <div className="modal-actions">
            <button type="button" className="button button-secondary" onClick={onClose} disabled={busy}>Cancel</button>
            <button type="submit" className="button button-primary" disabled={busy}>{busy ? "Saving…" : trigger ? "Save trigger" : "Create trigger"}</button>
          </div>
        </form>
      </section>
    </div>
  );
}
