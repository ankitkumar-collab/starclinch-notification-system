import { useCallback, useEffect, useMemo, useState } from "react";
import { csrfHeaders, errorMessage, request } from "./api.js";
import { TemplateEditorModal, TestSendModal } from "./TemplateEditorModal.jsx";
import TriggerEditorModal from "./TriggerEditorModal.jsx";

const CHANNELS = [
  { key: "whatsapp", label: "WhatsApp", subtitle: "Cloud API" },
  { key: "email", label: "Email", subtitle: "Transactional" },
  { key: "web_push", label: "Web Push", subtitle: "Browser only" },
];

function TemplateCell({ trigger, channel, template, onEdit, onToggle, onTest, busy }) {
  return (
    <div className="template-cell">
      <div className="cell-state">
        <span className={`state-dot ${template ? (template.is_enabled ? "is-enabled" : "is-disabled") : "is-empty"}`} />
        <div>
          <strong>{template ? (template.is_enabled ? "Enabled" : "Disabled") : "No template"}</strong>
          <small>{template ? `Updated ${new Date(template.updated_at).toLocaleDateString()}` : "Configure this channel"}</small>
        </div>
      </div>
      <div className="cell-actions">
        <button type="button" className="button button-small button-primary" onClick={() => onEdit(trigger, channel, template)}>
          {template ? "Edit" : "Create"}
        </button>
        {template && (
          <>
            <button type="button" className="button button-small button-secondary" onClick={() => onToggle(template)} disabled={busy}>
              {busy ? "Saving…" : template.is_enabled ? "Disable" : "Enable"}
            </button>
            <button type="button" className="button button-small button-quiet" onClick={() => onTest(trigger, template)}>
              Test send
            </button>
          </>
        )}
      </div>
    </div>
  );
}

export default function NotificationSettingsPage() {
  const [triggers, setTriggers] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  const [notice, setNotice] = useState("");
  const [editing, setEditing] = useState(null);
  const [testing, setTesting] = useState(null);
  const [editingTrigger, setEditingTrigger] = useState(null);
  const [addingTrigger, setAddingTrigger] = useState(false);
  const [busyTemplate, setBusyTemplate] = useState(null);

  const load = useCallback(async (quiet = false) => {
    if (quiet) setRefreshing(true);
    else setLoading(true);
    setLoadError("");
    try {
      const [triggerData, templateData] = await Promise.all([
        request("/api/admin/triggers/"),
        request("/api/admin/templates/"),
      ]);
      setTriggers(Array.isArray(triggerData) ? triggerData : triggerData.results || []);
      setTemplates(Array.isArray(templateData) ? templateData : templateData.results || []);
    } catch (error) {
      setLoadError(errorMessage(error));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const templateIndex = useMemo(() => {
    const index = new Map();
    templates.forEach((template) => index.set(`${template.trigger}:${template.channel}`, template));
    return index;
  }, [templates]);

  function startEdit(trigger, channel, template) {
    setNotice("");
    setActionError("");
    setEditing({ trigger, channel: channel.key, template });
  }

  async function saveTemplate(saved, message) {
    setTemplates((current) => {
      const withoutCurrent = current.filter((item) => item.id !== saved.id && !(item.trigger === saved.trigger && item.channel === saved.channel));
      return [...withoutCurrent, saved];
    });
    setEditing(null);
    setNotice(message);
  }

  function saveTrigger(saved, message) {
    setTriggers((current) => {
      const withoutCurrent = current.filter((item) => item.id !== saved.id);
      return [...withoutCurrent, saved].sort((left, right) => left.name.localeCompare(right.name));
    });
    setEditingTrigger(null);
    setAddingTrigger(false);
    setNotice(message);
    setActionError("");
  }

  async function toggleTemplate(template) {
    setBusyTemplate(template.id);
    setActionError("");
    setNotice("");
    try {
      const changed = await request(`/api/admin/templates/${template.id}/`, {
        method: "PATCH",
        headers: csrfHeaders(),
        body: JSON.stringify({ is_enabled: !template.is_enabled }),
      });
      setTemplates((current) => current.map((item) => item.id === changed.id ? changed : item));
      setNotice(`Template ${changed.is_enabled ? "enabled" : "disabled"}.`);
    } catch (error) {
      setActionError(errorMessage(error));
    } finally {
      setBusyTemplate(null);
    }
  }

  return (
    <>
      <section className="page-heading">
        <div>
          <p className="eyebrow">Admin console / Notification settings</p>
          <h1>Notification settings</h1>
          <p className="lead">Manage each trigger and its delivery channels from one place.</p>
        </div>
        <div className="heading-actions">
          <button type="button" className="button button-secondary refresh-button" onClick={() => void load(true)} disabled={refreshing || loading}>
            <span aria-hidden="true">↻</span> {refreshing ? "Refreshing…" : "Refresh"}
          </button>
          <button type="button" className="button button-primary" onClick={() => setAddingTrigger(true)}>＋ Add trigger</button>
        </div>
      </section>

      <div className="summary-strip">
        <div><span className="summary-number">{loading ? "—" : triggers.length}</span><span>Triggers</span></div>
        <div><span className="summary-number">{loading ? "—" : templates.filter((item) => item.is_enabled).length}</span><span>Enabled templates</span></div>
        <div className="summary-note"><span className="state-dot is-enabled" /> Changes are saved to the backend</div>
      </div>

      {loadError && <div className="notice notice-error page-notice" role="alert">{loadError}</div>}
      {actionError && <div className="notice notice-error page-notice" role="alert">{actionError}</div>}
      {notice && <div className="notice notice-success page-notice" role="status">{notice}</div>}

      <section className="table-panel" aria-label="Notification template matrix">
        {loading ? (
          <div className="loading-panel"><span className="spinner" /> Loading triggers and templates…</div>
        ) : !loadError && triggers.length === 0 ? (
          <div className="empty-state">
            <div className="empty-icon">◇</div>
            <h2>No triggers configured</h2>
            <p>Add a Login, Logout, or other website event to create its row in the notification matrix.</p>
            <button type="button" className="button button-primary" onClick={() => setAddingTrigger(true)}>Add your first trigger</button>
          </div>
        ) : !loadError ? (
          <div className="table-scroll">
            <table className="notification-table">
              <thead>
                <tr>
                  <th scope="col" className="trigger-column">Trigger</th>
                  {CHANNELS.map((channel) => (
                    <th scope="col" key={channel.key}>
                      <div className="channel-heading"><span>{channel.label}</span><small>{channel.subtitle}</small></div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {triggers.map((trigger) => (
                  <tr key={trigger.id}>
                    <th scope="row" className="trigger-cell">
                      <div className="trigger-row-layout">
                        <span className={`trigger-mark ${trigger.key === "login" ? "mark-login" : trigger.key === "logout" ? "mark-logout" : "mark-other"}`}>
                          {trigger.key === "login" ? "↗" : trigger.key === "logout" ? "↙" : "◇"}
                        </span>
                        <span className="trigger-copy"><strong>{trigger.name}</strong><code>{trigger.key}</code></span>
                        <span className="trigger-tools">
                          <button type="button" className="button button-small button-quiet trigger-edit-button" onClick={() => setEditingTrigger(trigger)}>Edit</button>
                          {!trigger.is_active && <span className="pill pill-muted">Inactive</span>}
                        </span>
                      </div>
                    </th>
                    {CHANNELS.map((channel) => {
                      const template = templateIndex.get(`${trigger.id}:${channel.key}`);
                      return (
                        <td key={channel.key}>
                          <TemplateCell
                            trigger={trigger}
                            channel={channel}
                            template={template}
                            onEdit={startEdit}
                            onToggle={toggleTemplate}
                            onTest={(row, item) => setTesting({ trigger: row, template: item })}
                            busy={busyTemplate === template?.id}
                          />
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </section>

      <p className="footnote">A provider’s accepted response means processing was accepted; it does not confirm delivery to a device or inbox.</p>
      {editing && (
        <TemplateEditorModal
          key={`${editing.trigger.id}-${editing.channel}-${editing.template?.id || "new"}`}
          trigger={editing.trigger}
          channel={editing.channel}
          template={editing.template}
          onClose={() => setEditing(null)}
          onSaved={saveTemplate}
        />
      )}
      {testing && <TestSendModal trigger={testing.trigger} template={testing.template} onClose={() => setTesting(null)} />}
      {(addingTrigger || editingTrigger) && (
        <TriggerEditorModal
          trigger={editingTrigger}
          onClose={() => { setAddingTrigger(false); setEditingTrigger(null); }}
          onSaved={saveTrigger}
        />
      )}
    </>
  );
}
