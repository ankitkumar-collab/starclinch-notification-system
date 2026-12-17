import { useState } from "react";
import { csrfHeaders, errorMessage, request } from "./api.js";

function jsonText(value) {
  return JSON.stringify(value || {}, null, 2);
}

function ModalFrame({ title, description, onClose, children }) {
  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section className="modal-card" role="dialog" aria-modal="true" aria-labelledby="modal-title">
        <div className="modal-heading">
          <div>
            <p className="eyebrow">Template workspace</p>
            <h2 id="modal-title">{title}</h2>
            <p className="muted">{description}</p>
          </div>
          <button type="button" className="icon-button" aria-label="Close dialog" onClick={onClose}>×</button>
        </div>
        {children}
      </section>
    </div>
  );
}

export function TemplateEditorModal({ trigger, channel, template, onClose, onSaved }) {
  const [title, setTitle] = useState(template?.title || "");
  const [subject, setSubject] = useState(template?.subject || "");
  const [body, setBody] = useState(template?.body || "");
  const [whatsappTemplate, setWhatsAppTemplate] = useState(jsonText(template?.whatsapp_template || {
    name: "",
    language: "en_US",
    category: "UTILITY",
    status: "APPROVED",
    components: [{ type: "BODY", text: "" }],
  }));
  const [mappings, setMappings] = useState(jsonText(template?.variable_mappings));
  const [enabled, setEnabled] = useState(template?.is_enabled ?? true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    let variableMappings;
    let approvedData;
    try {
      variableMappings = JSON.parse(mappings);
      if (!variableMappings || Array.isArray(variableMappings) || typeof variableMappings !== "object") {
        throw new Error("Variable mappings must be a JSON object.");
      }
      if (channel === "whatsapp") {
        approvedData = JSON.parse(whatsappTemplate);
        if (!approvedData || Array.isArray(approvedData) || typeof approvedData !== "object") {
          throw new Error("WhatsApp template data must be a JSON object.");
        }
      }
    } catch (parseError) {
      setError(parseError.message.startsWith("Unexpected") ? `Check the JSON syntax: ${parseError.message}` : parseError.message);
      setBusy(false);
      return;
    }

    const payload = {
      trigger: trigger.id,
      channel,
      title: channel === "web_push" ? title : "",
      subject: channel === "email" ? subject : "",
      body: channel === "whatsapp" ? "" : body,
      whatsapp_template: channel === "whatsapp" ? approvedData : {},
      variable_mappings: variableMappings,
      is_enabled: enabled,
    };
    try {
      const saved = await request(
        template ? `/api/admin/templates/${template.id}/` : "/api/admin/templates/",
        {
          method: template ? "PATCH" : "POST",
          headers: csrfHeaders(),
          body: JSON.stringify(payload),
        },
      );
      onSaved(saved, template ? "Template changes saved." : "Template created.");
    } catch (saveError) {
      setError(errorMessage(saveError));
    } finally {
      setBusy(false);
    }
  }

  const channelName = { whatsapp: "WhatsApp", email: "Email", web_push: "Web Push" }[channel];
  return (
    <ModalFrame
      title={`${template ? "Edit" : "Create"} ${channelName} template`}
      description={`${trigger.name} · ${trigger.key}`}
      onClose={onClose}
    >
      <form className="form-stack" onSubmit={submit}>
        {channel === "whatsapp" ? (
          <>
            <label className="field-label" htmlFor="wa-approved-template">
              Approved WhatsApp template structure
              <span className="field-hint">Paste the approved template name, language, status, and components.</span>
            </label>
            <textarea
              id="wa-approved-template"
              className="code-input"
              rows="11"
              value={whatsappTemplate}
              onChange={(event) => setWhatsAppTemplate(event.target.value)}
              spellCheck="false"
              required
            />
          </>
        ) : (
          <>
            {channel === "email" && (
              <label className="field-label">
                Subject
                <input value={subject} onChange={(event) => setSubject(event.target.value)} required maxLength="255" />
              </label>
            )}
            {channel === "web_push" && (
              <label className="field-label">
                Notification title
                <input value={title} onChange={(event) => setTitle(event.target.value)} required maxLength="160" />
              </label>
            )}
            <label className="field-label">
              Body
              <textarea value={body} onChange={(event) => setBody(event.target.value)} rows="6" required />
            </label>
          </>
        )}
        <label className="field-label" htmlFor="variable-mappings">
          Variable mappings
          <span className="field-hint">Map placeholders to safe values such as user.first_name or recipient.email.</span>
        </label>
        <textarea
          id="variable-mappings"
          className="code-input"
          rows="5"
          value={mappings}
          onChange={(event) => setMappings(event.target.value)}
          spellCheck="false"
          required
        />
        <label className="toggle-line">
          <input type="checkbox" checked={enabled} onChange={(event) => setEnabled(event.target.checked)} />
          <span><strong>Template enabled</strong><small>Enabled templates are attempted when this trigger fires.</small></span>
        </label>
        {error && <p className="notice notice-error" role="alert">{error}</p>}
        <div className="modal-actions">
          <button type="button" className="button button-secondary" onClick={onClose} disabled={busy}>Cancel</button>
          <button type="submit" className="button button-primary" disabled={busy}>
            {busy ? "Saving…" : template ? "Save changes" : "Create template"}
          </button>
        </div>
      </form>
    </ModalFrame>
  );
}

export function TestSendModal({ trigger, template, onClose }) {
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [recipientContext, setRecipientContext] = useState("{}");
  const [eventContext, setEventContext] = useState("{}");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState("");
  const channelName = { whatsapp: "WhatsApp", email: "Email", web_push: "Web Push" }[template.channel];

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setResult("");
    let recipient;
    let eventValues;
    try {
      recipient = JSON.parse(recipientContext);
      eventValues = JSON.parse(eventContext);
      if (!recipient || Array.isArray(recipient) || typeof recipient !== "object") throw new Error("Recipient context must be a JSON object.");
      if (!eventValues || Array.isArray(eventValues) || typeof eventValues !== "object") throw new Error("Event context must be a JSON object.");
    } catch (parseError) {
      setError(parseError.message.startsWith("Unexpected") ? `Check the JSON syntax: ${parseError.message}` : parseError.message);
      setBusy(false);
      return;
    }
    const payload = { recipient_context: recipient, event_context: eventValues };
    if (template.channel === "whatsapp") payload.phone = phone;
    if (template.channel === "email") payload.email = email;
    try {
      const accepted = await request(`/api/admin/templates/${template.id}/test-send/`, {
        method: "POST",
        headers: csrfHeaders(),
        body: JSON.stringify(payload),
      });
      setResult(accepted.message || "Provider accepted the request. Delivery is not confirmed.");
    } catch (sendError) {
      setError(errorMessage(sendError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <ModalFrame title={`Test ${channelName}`} description={`${trigger.name} · sends to your test recipient`} onClose={onClose}>
      <form className="form-stack" onSubmit={submit}>
        {template.channel === "whatsapp" && (
          <label className="field-label">Test phone number<input value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="+15551234567" required /></label>
        )}
        {template.channel === "email" && (
          <label className="field-label">Test email address<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" required /></label>
        )}
        {template.channel === "web_push" && <p className="notice notice-info">This test targets the active browser subscription linked to your admin account.</p>}
        <label className="field-label">Recipient context (JSON)<textarea className="code-input" rows="3" value={recipientContext} onChange={(event) => setRecipientContext(event.target.value)} /></label>
        <label className="field-label">Event context (JSON)<textarea className="code-input" rows="3" value={eventContext} onChange={(event) => setEventContext(event.target.value)} /></label>
        {error && <p className="notice notice-error" role="alert">{error}</p>}
        {result && <p className="notice notice-success" role="status">{result}</p>}
        <div className="modal-actions">
          <button type="button" className="button button-secondary" onClick={onClose}>Close</button>
          <button type="submit" className="button button-primary" disabled={busy}>
            {busy ? "Sending…" : "Send test"}
          </button>
        </div>
      </form>
    </ModalFrame>
  );
}
