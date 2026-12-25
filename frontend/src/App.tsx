import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import {
  Activity,
  Archive,
  ArrowDownToLine,
  ArrowUpRight,
  Boxes,
  Check,
  ChevronDown,
  CircleHelp,
  Clock3,
  Code2,
  Database,
  FileStack,
  FlaskConical,
  Gauge,
  Layers3,
  LoaderCircle,
  LockKeyhole,
  Menu,
  Play,
  Plus,
  RefreshCw,
  Rocket,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  X,
  XCircle,
} from "lucide-react";
import {
  api,
  getActorSubject,
  getBearerToken,
  jsonBody,
  newIdempotencyKey,
  setActorSubject,
  setBearerToken,
  type Artifact,
  type Dataset,
  type ModelVersion,
  type Organization,
  type Pipeline,
  type PipelineStep,
  type Policy,
  type Project,
  type Run,
  type RunAttempt,
} from "./api";

type View = "overview" | "runs" | "datasets" | "pipelines" | "artifacts" | "models" | "policies";
type Notice = { kind: "success" | "error"; text: string };

const navigation: { id: View; label: string; icon: typeof Gauge; group: string }[] = [
  { id: "overview", label: "Overview", icon: Gauge, group: "WORKSPACE" },
  { id: "datasets", label: "Datasets", icon: Database, group: "BUILD" },
  { id: "pipelines", label: "Pipelines", icon: Layers3, group: "BUILD" },
  { id: "runs", label: "Runs", icon: Activity, group: "BUILD" },
  { id: "artifacts", label: "Artifacts", icon: FileStack, group: "BUILD" },
  { id: "models", label: "Model registry", icon: Boxes, group: "SHIP" },
  { id: "policies", label: "Policies", icon: ShieldCheck, group: "SHIP" },
];

const initialPipeline = JSON.stringify(
  {
    steps: [
      {
        key: "train",
        type: "command",
        command: ["python", "-c", "print('Model training step')"],
        timeout_seconds: 300,
      },
    ],
  },
  null,
  2,
);

function slugify(value: string): string {
  return value
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

function shortId(value: string): string {
  return value.slice(0, 8);
}

function statusClass(value: string): string {
  return `status status-${value.replaceAll("_", "-")}`;
}

function App() {
  const [view, setView] = useState<View>("overview");
  const [subject, setSubject] = useState(getActorSubject);
  const [token, setToken] = useState(getBearerToken);
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [organizationId, setOrganizationId] = useState(
    localStorage.getItem("amf.organization") || "",
  );
  const [projectId, setProjectId] = useState(localStorage.getItem("amf.project") || "");
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [pipelines, setPipelines] = useState<Pipeline[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [models, setModels] = useState<ModelVersion[]>([]);
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [selectedRun, setSelectedRun] = useState<Run | null>(null);
  const [runArtifacts, setRunArtifacts] = useState<Artifact[]>([]);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [showOrgModal, setShowOrgModal] = useState(false);
  const [showProjectModal, setShowProjectModal] = useState(false);
  const [showDatasetModal, setShowDatasetModal] = useState(false);
  const [showVersionModal, setShowVersionModal] = useState(false);
  const [showPipelineModal, setShowPipelineModal] = useState(false);
  const [showModelModal, setShowModelModal] = useState(false);
  const [showPolicyModal, setShowPolicyModal] = useState(false);
  const [showIdentityModal, setShowIdentityModal] = useState(false);
  const [showWorkspaceModal, setShowWorkspaceModal] = useState(false);
  const [versionDataset, setVersionDataset] = useState<Dataset | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const organization = organizations.find((item) => item.id === organizationId);
  const project = projects.find((item) => item.id === projectId);
  const activeRuns = useMemo(
    () => runs.filter((run) => ["queued", "leased", "running", "cancel_requested"].includes(run.status)).length,
    [runs],
  );
  const successRate = useMemo(() => {
    const finished = runs.filter((run) =>
      ["succeeded", "failed", "cancelled", "timed_out"].includes(run.status),
    );
    if (!finished.length) return "—";
    return `${Math.round(
      (finished.filter((run) => run.status === "succeeded").length / finished.length) * 100,
    )}%`;
  }, [runs]);

  const refresh = useCallback(() => setRefreshKey((key) => key + 1), []);
  const reportError = useCallback(
    (error: Error) => setNotice({ kind: "error", text: error.message }),
    [],
  );

  useEffect(() => {
    let active = true;
    setLoading(true);
    api<Organization[]>("/v1/organizations")
      .then((items) => {
        if (!active) return;
        setOrganizations(items);
        const preferred = items.find((item) => item.id === organizationId) || items[0];
        setOrganizationId(preferred?.id || "");
      })
      .catch((error: Error) => {
        if (active) setNotice({ kind: "error", text: error.message });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [subject, token, refreshKey]);

  useEffect(() => {
    if (!organizationId) {
      setProjects([]);
      setProjectId("");
      return;
    }
    let active = true;
    api<Project[]>(`/v1/organizations/${organizationId}/projects`)
      .then((items) => {
        if (!active) return;
        setProjects(items);
        const preferred = items.find((item) => item.id === projectId) || items[0];
        setProjectId(preferred?.id || "");
      })
      .catch((error: Error) => {
        if (active) setNotice({ kind: "error", text: error.message });
      });
    return () => {
      active = false;
    };
  }, [organizationId, refreshKey]);

  useEffect(() => {
    if (!projectId) {
      setDatasets([]);
      setPipelines([]);
      setRuns([]);
      setModels([]);
      setArtifacts([]);
      setPolicies([]);
      return;
    }
    let active = true;
    Promise.all([
      api<Dataset[]>(`/v1/projects/${projectId}/datasets`),
      api<Pipeline[]>(`/v1/projects/${projectId}/pipelines`),
      api<Run[]>(`/v1/projects/${projectId}/runs`),
      api<ModelVersion[]>(`/v1/projects/${projectId}/models`),
      api<Artifact[]>(`/v1/projects/${projectId}/artifacts`),
      api<Policy[]>(`/v1/projects/${projectId}/policies`),
    ])
      .then(([datasetRows, pipelineRows, runRows, modelRows, artifactRows, policyRows]) => {
        if (!active) return;
        setDatasets(datasetRows);
        setPipelines(pipelineRows);
        setRuns(runRows);
        setModels(modelRows);
        setArtifacts(artifactRows);
        setPolicies(policyRows);
        setSelectedRun((current) => {
          if (!current) return null;
          const latest = runRows.find((run) => run.id === current.id);
          return latest ? { ...latest, attempts: current.attempts } : null;
        });
      })
      .catch((error: Error) => {
        if (active) setNotice({ kind: "error", text: error.message });
      });
    return () => {
      active = false;
    };
  }, [projectId, refreshKey]);

  useEffect(() => {
    if (!selectedRun || !projectId) {
      setRunArtifacts([]);
      return;
    }
    let active = true;
    api<Artifact[]>(`/v1/projects/${projectId}/runs/${selectedRun.id}/artifacts`)
      .then((items) => {
        if (active) setRunArtifacts(items);
      })
      .catch((error: Error) => {
        if (active) setNotice({ kind: "error", text: error.message });
      });
    return () => {
      active = false;
    };
  }, [selectedRun?.id, projectId, refreshKey]);

  useEffect(() => {
    if (!projectId) return;
    const timer = window.setInterval(refresh, 7000);
    return () => window.clearInterval(timer);
  }, [projectId, refresh]);

  useEffect(() => {
    if (organizationId) localStorage.setItem("amf.organization", organizationId);
    else localStorage.removeItem("amf.organization");
  }, [organizationId]);

  useEffect(() => {
    if (projectId) localStorage.setItem("amf.project", projectId);
    else localStorage.removeItem("amf.project");
  }, [projectId]);

  async function perform(action: () => Promise<void>, success?: string): Promise<void> {
    setBusy(true);
    setNotice(null);
    try {
      await action();
      if (success) setNotice({ kind: "success", text: success });
      refresh();
    } catch (error) {
      setNotice({
        kind: "error",
        text: error instanceof Error ? error.message : "The request failed.",
      });
    } finally {
      setBusy(false);
    }
  }

  async function createOrganization(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const item = await api<Organization>("/v1/organizations", {
      method: "POST",
      body: jsonBody({
        name: form.get("name"),
        slug: form.get("slug"),
      }),
    });
    setOrganizations((current) => [item, ...current]);
    setOrganizationId(item.id);
    setProjects([]);
    setProjectId("");
    setShowOrgModal(false);
    setNotice({ kind: "success", text: `${item.name} is ready. Create a project to get started.` });
  }

  async function createProject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!organizationId) return;
    const form = new FormData(event.currentTarget);
    const item = await api<Project>("/v1/projects", {
      method: "POST",
      body: jsonBody({
        organization_id: organizationId,
        name: form.get("name"),
        slug: form.get("slug"),
      }),
    });
    setProjects((current) => [item, ...current]);
    setProjectId(item.id);
    setShowProjectModal(false);
    setNotice({ kind: "success", text: `Project ${item.name} created.` });
  }

  async function createDataset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!projectId) return;
    const form = new FormData(event.currentTarget);
    await api(`/v1/projects/${projectId}/datasets`, {
      method: "POST",
      body: jsonBody({ name: form.get("name"), description: form.get("description") || null }),
    });
    setShowDatasetModal(false);
    refresh();
    setNotice({ kind: "success", text: "Dataset registered." });
  }

  async function createDatasetVersion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!projectId || !versionDataset) return;
    const form = new FormData(event.currentTarget);
    await api(`/v1/projects/${projectId}/datasets/${versionDataset.id}/versions`, {
      method: "POST",
      headers: { "Idempotency-Key": newIdempotencyKey() },
      body: jsonBody({
        version: form.get("version"),
        manifest_object_key: form.get("object_key"),
        manifest_sha256: form.get("sha256"),
        size_bytes: Number(form.get("size_bytes")),
      }),
    });
    setShowVersionModal(false);
    setVersionDataset(null);
    setNotice({ kind: "success", text: `Version registered for ${versionDataset.name}.` });
  }

  async function createPipeline(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!projectId) return;
    const form = new FormData(event.currentTarget);
    let definition: { steps: PipelineStep[] };
    try {
      definition = JSON.parse(String(form.get("definition"))) as { steps: PipelineStep[] };
      if (!Array.isArray(definition.steps) || definition.steps.length === 0) {
        throw new Error("Pipeline must include at least one step.");
      }
    } catch (error) {
      setNotice({
        kind: "error",
        text: error instanceof Error ? error.message : "Pipeline definition must be valid JSON.",
      });
      return;
    }
    await api(`/v1/projects/${projectId}/pipelines`, {
      method: "POST",
      body: jsonBody({ name: form.get("name"), definition }),
    });
    setShowPipelineModal(false);
    setNotice({ kind: "success", text: "Pipeline saved and ready to run." });
  }

  async function submitRun(pipeline: Pipeline) {
    if (!projectId) return;
    const created = await api<{ id: string }>(`/v1/projects/${projectId}/runs`, {
      method: "POST",
      headers: { "X-Idempotency-Key": newIdempotencyKey() },
      body: jsonBody({ pipeline_definition_id: pipeline.id, parameters: {} }),
    });
    setView("runs");
    setNotice({ kind: "success", text: `Run ${shortId(created.id)} queued.` });
    setRefreshKey((key) => key + 1);
  }

  async function createModel(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!projectId) return;
    const form = new FormData(event.currentTarget);
    const sourceRunId = String(form.get("source_run_id"));
    const sourceArtifacts = await api<Artifact[]>(
      `/v1/projects/${projectId}/runs/${sourceRunId}/artifacts`,
    );
    const chosenArtifact = sourceArtifacts.find((artifact) => artifact.id === form.get("artifact_id"));
    if (!chosenArtifact) throw new Error("Choose a verified artifact produced by the selected run.");
    await api(`/v1/projects/${projectId}/models`, {
      method: "POST",
      body: jsonBody({
        name: form.get("name"),
        version: form.get("version"),
        artifact_id: chosenArtifact.id,
        source_run_id: sourceRunId,
        model_format: form.get("model_format"),
        signature: {},
        dependency_manifest: {},
        metrics: {},
      }),
    });
    setShowModelModal(false);
    setNotice({ kind: "success", text: "Model version registered as a draft." });
  }

  async function createPolicy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!projectId) return;
    const form = new FormData(event.currentTarget);
    await api(`/v1/projects/${projectId}/policies`, {
      method: "POST",
      body: jsonBody({
        policy_key: form.get("policy_key"),
        scope: "model_promotion",
        policy: {
          minimum_accuracy: Number(form.get("minimum_accuracy")),
          require_verified_artifact: form.get("verified_artifact") === "on",
        },
      }),
    });
    setShowPolicyModal(false);
    setNotice({ kind: "success", text: "Promotion policy saved." });
  }

  async function createArtifact(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!projectId) return;
    const form = new FormData(event.currentTarget);
    const file = form.get("file");
    if (!(file instanceof File) || file.size === 0) {
      throw new Error("Choose a non-empty artifact file.");
    }
    if (file.size > 50 * 1024 * 1024) {
      throw new Error("Artifact exceeds the 50 MiB upload limit.");
    }
    const dataUrl = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        if (typeof reader.result === "string") resolve(reader.result);
        else reject(new Error("Unable to read the selected artifact file."));
      };
      reader.onerror = () => reject(new Error("Unable to read the selected artifact file."));
      reader.readAsDataURL(file);
    });
    const contentBase64 = dataUrl.split(",", 2)[1];
    if (!contentBase64) throw new Error("Artifact file did not produce valid Base64 content.");
    await api(`/v1/projects/${projectId}/artifacts`, {
      method: "POST",
      body: jsonBody({
        kind: form.get("kind"),
        name: file.name,
        content_type: file.type || "application/octet-stream",
        content_base64: contentBase64,
        run_id: form.get("run_id") || null,
      }),
    });
    refresh();
    setNotice({ kind: "success", text: "Artifact uploaded and checksum verified." });
  }

  function saveIdentity(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const nextSubject = String(form.get("subject")).trim();
    if (!nextSubject) {
      setNotice({ kind: "error", text: "Workspace identity cannot be empty." });
      return;
    }
    setActorSubject(nextSubject);
    setBearerToken(String(form.get("token") || "").trim());
    setSubject(nextSubject);
    setToken(String(form.get("token") || "").trim());
    setShowIdentityModal(false);
    setNotice({ kind: "success", text: "API identity settings saved." });
  }

  async function updateModel(
    model: ModelVersion,
    action: "evaluate" | "approve" | "reject" | "retire",
    metrics?: Record<string, unknown>,
  ) {
    if (!projectId) return;
    if (action === "evaluate") {
      await api(`/v1/projects/${projectId}/models/${model.id}/evaluate`, {
        method: "POST",
        body: jsonBody({ metrics: metrics || model.metrics || {} }),
      });
    } else if (action === "retire") {
      await api(`/v1/projects/${projectId}/models/${model.id}/retire`, { method: "POST" });
    } else {
      await api(`/v1/projects/${projectId}/models/${model.id}/approval`, {
        method: "POST",
        body: jsonBody({ decision: action === "approve" ? "approved" : "rejected" }),
      });
    }
    setNotice({
      kind: "success",
      text: action === "evaluate" ? "Evaluation complete." : `Model ${action} action completed.`,
    });
    refresh();
  }

  async function downloadArtifact(artifact: Artifact) {
    if (!projectId) return;
    const headers = new Headers({ "X-Actor-Subject": getActorSubject() });
    const currentToken = getBearerToken();
    if (currentToken) headers.set("Authorization", `Bearer ${currentToken}`);
    const response = await fetch(
      `/api/v1/projects/${projectId}/artifacts/${artifact.id}`,
      { headers },
    );
    if (!response.ok) throw new Error(`Artifact download failed (${response.status}).`);
    const objectUrl = URL.createObjectURL(await response.blob());
    const anchor = document.createElement("a");
    anchor.href = objectUrl;
    anchor.download = artifact.name;
    anchor.click();
    URL.revokeObjectURL(objectUrl);
  }

  const currentTitle = navigation.find((item) => item.id === view)?.label || "Overview";

  return (
    <div className="app-shell">
      <aside className={`sidebar ${mobileNavOpen ? "sidebar-open" : ""}`}>
        <div className="brand">
          <div className="brand-mark"><Sparkles size={20} /></div>
          <div><strong>model<span>factory</span></strong><small>CONTROL PLANE</small></div>
          <button className="icon-button mobile-close" onClick={() => setMobileNavOpen(false)} aria-label="Close navigation"><X size={18} /></button>
        </div>
        <div className="workspace-label">WORKSPACE</div>
        <button className="workspace-switch" onClick={() => setShowWorkspaceModal(true)}>
          <span className="workspace-avatar">{organization?.name.slice(0, 1).toUpperCase() || "A"}</span>
          <span className="workspace-switch-name"><b>{organization?.name || "Your workspace"}</b><small>{project?.name || "Choose a project"}</small></span>
          <ChevronDown size={16} />
        </button>
        <nav className="side-nav">
          {navigation.map((item, index) => {
            const Icon = item.icon;
            const previousGroup = navigation[index - 1]?.group;
            return (
              <div key={item.id}>
                {item.group !== previousGroup && <div className="nav-group">{item.group}</div>}
                <button
                  className={`nav-item ${view === item.id ? "nav-item-active" : ""}`}
                  onClick={() => {
                    setView(item.id);
                    setMobileNavOpen(false);
                  }}
                >
                  <Icon size={17} strokeWidth={1.8} />
                  <span>{item.label}</span>
                  {item.id === "runs" && activeRuns > 0 && <span className="nav-count">{activeRuns}</span>}
                </button>
              </div>
            );
          })}
        </nav>
        <div className="sidebar-bottom">
          <a className="nav-item docs-link" href="/api/docs" target="_blank" rel="noreferrer">
            <CircleHelp size={17} /><span>API documentation</span><ArrowUpRight size={14} />
          </a>
          <div className="sidebar-health"><span className="pulse-dot" /> API connected <span className="health-env">LOCAL</span></div>
          <div className="sidebar-user">
            <div className="user-avatar">{subject.slice(0, 1).toUpperCase() || "U"}</div>
            <div className="user-info"><b>{subject}</b><small>Workspace identity</small></div>
            <button className="icon-button" onClick={() => setShowIdentityModal(true)} aria-label="Identity settings"><Settings2 size={17} /></button>
          </div>
        </div>
      </aside>

      {mobileNavOpen && <button className="mobile-backdrop" onClick={() => setMobileNavOpen(false)} aria-label="Close navigation" />}

      <main className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button className="icon-button mobile-menu" onClick={() => setMobileNavOpen(true)} aria-label="Open navigation"><Menu size={19} /></button>
            <div className="breadcrumbs"><span>Workspace</span><b>/</b><strong>{currentTitle}</strong></div>
          </div>
          <div className="topbar-actions">
            {projects.length > 0 && (
              <label className="project-select-wrap">
                <span>PROJECT</span>
                <select value={projectId} onChange={(event) => setProjectId(event.target.value)}>
                  {projects.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}
                </select>
                <ChevronDown size={14} />
              </label>
            )}
            <button className="icon-button refresh-button" onClick={refresh} title="Refresh workspace"><RefreshCw size={17} /></button>
            <a className="topbar-docs" href="/api/docs" target="_blank" rel="noreferrer">Docs <ArrowUpRight size={13} /></a>
          </div>
        </header>

        <div className="page-content">
          {notice && (
            <div className={`notice notice-${notice.kind}`} role="status">
              {notice.kind === "success" ? <Check size={16} /> : <XCircle size={16} />}
              <span>{notice.text}</span>
              <button onClick={() => setNotice(null)} aria-label="Dismiss message"><X size={15} /></button>
            </div>
          )}

          {!projectId ? (
            <Onboarding
              loading={loading}
              hasOrganization={organizations.length > 0}
              onCreateOrganization={() => setShowOrgModal(true)}
              onCreateProject={() => setShowProjectModal(true)}
              projects={projects}
              onSelectProject={setProjectId}
            />
          ) : (
            <>
              {view === "overview" && (
                <Overview
                  project={project}
                  organization={organization}
                  runs={runs}
                  datasets={datasets}
                  pipelines={pipelines}
                  models={models}
                  activeRuns={activeRuns}
                  successRate={successRate}
                  onOpenView={setView}
                  onSelectRun={(run) => {
                    setSelectedRun(run);
                    setView("runs");
                  }}
                  onCreateProject={() => setShowProjectModal(true)}
                />
              )}
              {view === "datasets" && (
                <DatasetsView
                  datasets={datasets}
                  projectId={projectId}
                  busy={busy}
                  onError={reportError}
                  onCreate={() => setShowDatasetModal(true)}
                  onAddVersion={(dataset) => {
                    setVersionDataset(dataset);
                    setShowVersionModal(true);
                  }}
                />
              )}
              {view === "pipelines" && (
                <PipelinesView
                  pipelines={pipelines}
                  busy={busy}
                  onCreate={() => setShowPipelineModal(true)}
                  onRun={(pipeline) => perform(() => submitRun(pipeline))}
                />
              )}
              {view === "runs" && (
                <RunsView
                  runs={runs}
                  selectedRun={selectedRun}
                  artifacts={runArtifacts}
                  busy={busy}
                  onSelect={(run) => {
                    if (!run) {
                      setSelectedRun(null);
                      return;
                    }
                    api<{ attempts: Run["attempts"] }>(`/v1/projects/${projectId}/runs/${run.id}`)
                      .then((detail) => setSelectedRun({ ...run, attempts: detail.attempts }))
                      .catch((error: Error) => setNotice({ kind: "error", text: error.message }));
                  }}
                  onCancel={(run) => perform(async () => {
                    await api(`/v1/projects/${projectId}/runs/${run.id}/cancel`, { method: "POST" });
                  }, "Cancellation requested.")}
                  onRetry={(run) => perform(async () => {
                    await api(`/v1/projects/${projectId}/runs/${run.id}/retry`, { method: "POST" });
                  }, "Retry queued.")}
                  onDownload={(artifact) => perform(() => downloadArtifact(artifact))}
                />
              )}
              {view === "artifacts" && (
                <ArtifactsView
                  artifacts={artifacts}
                  runs={runs}
                  busy={busy}
                  onUpload={(event) => perform(() => createArtifact(event))}
                  onDownload={(artifact) => perform(() => downloadArtifact(artifact))}
                />
              )}
              {view === "models" && (
                <ModelsView
                  models={models}
                  runs={runs}
                  busy={busy}
                  onCreate={() => setShowModelModal(true)}
                  onAction={(model, action, metrics) => perform(() => updateModel(model, action, metrics))}
                />
              )}
              {view === "policies" && (
                <PoliciesView
                  policies={policies}
                  busy={busy}
                  onCreate={() => setShowPolicyModal(true)}
                  onOpenDocs={() => window.open("/api/docs", "_blank", "noopener,noreferrer")}
                />
              )}
            </>
          )}
        </div>
      </main>

      {showOrgModal && (
        <Modal title="Create an organization" subtitle="Organizations are the top-level boundary for your teams and projects." onClose={() => setShowOrgModal(false)}>
          <NameSlugForm onSubmit={(event) => perform(() => createOrganization(event))} entity="organization" busy={busy} />
        </Modal>
      )}
      {showWorkspaceModal && (
        <WorkspacePickerModal
          organizations={organizations}
          projects={projects}
          organizationId={organizationId}
          projectId={projectId}
          onOrganizationChange={(id) => {
            setOrganizationId(id);
            setProjectId("");
          }}
          onProjectChange={(id) => {
            setProjectId(id);
            setShowWorkspaceModal(false);
          }}
          onCreateOrganization={() => {
            setShowWorkspaceModal(false);
            setShowOrgModal(true);
          }}
          onCreateProject={() => {
            setShowWorkspaceModal(false);
            setShowProjectModal(true);
          }}
          onClose={() => setShowWorkspaceModal(false)}
        />
      )}
      {showProjectModal && (
        <Modal title="Create a project" subtitle="A project keeps datasets, pipelines, runs, and models together." onClose={() => setShowProjectModal(false)}>
          <NameSlugForm onSubmit={(event) => perform(() => createProject(event))} entity="project" busy={busy} />
        </Modal>
      )}
      {showDatasetModal && (
        <Modal title="Register a dataset" subtitle="Create a dataset record before registering immutable versions." onClose={() => setShowDatasetModal(false)}>
          <form className="form-stack" onSubmit={(event) => perform(() => createDataset(event))}>
            <Field label="Dataset name"><input name="name" required maxLength={200} placeholder="Customer churn" /></Field>
            <Field label="Description"><textarea name="description" rows={3} placeholder="What does this dataset contain?" /></Field>
            <ModalActions onCancel={() => setShowDatasetModal(false)} busy={busy} action="Create dataset" />
          </form>
        </Modal>
      )}
      {showVersionModal && versionDataset && (
        <Modal title={`Add a version to ${versionDataset.name}`} subtitle="Versions are immutable references to a manifest object and checksum." onClose={() => setShowVersionModal(false)}>
          <form className="form-stack" onSubmit={(event) => perform(() => createDatasetVersion(event))}>
            <div className="form-grid">
              <Field label="Version"><input name="version" required placeholder="v1.0" /></Field>
              <Field label="Size (bytes)"><input name="size_bytes" required type="number" min="0" defaultValue="0" /></Field>
            </div>
            <Field label="Manifest object key"><input name="object_key" required placeholder="datasets/customer-churn/v1/manifest.json" /></Field>
            <Field label="SHA-256 checksum"><input name="sha256" required minLength={64} maxLength={64} placeholder="64-character SHA-256 digest" /></Field>
            <ModalActions onCancel={() => setShowVersionModal(false)} busy={busy} action="Register version" />
          </form>
        </Modal>
      )}
      {showPipelineModal && (
        <Modal title="Create a pipeline" subtitle="Define ordered execution steps as JSON. Commands run in the isolated worker workspace." onClose={() => setShowPipelineModal(false)} wide>
          <form className="form-stack" onSubmit={(event) => perform(() => createPipeline(event))}>
            <Field label="Pipeline name"><input name="name" required maxLength={200} placeholder="Baseline training" /></Field>
            <Field label="Pipeline definition">
              <textarea className="code-input" name="definition" required rows={13} defaultValue={initialPipeline} spellCheck={false} />
            </Field>
            <p className="form-hint"><Code2 size={14} /> Each step needs a unique <code>key</code> and may provide a command and timeout.</p>
            <ModalActions onCancel={() => setShowPipelineModal(false)} busy={busy} action="Save pipeline" />
          </form>
        </Modal>
      )}
      {showModelModal && (
        <ModelFormModal
          runs={runs.filter((run) => run.status === "succeeded")}
          projectId={projectId}
          busy={busy}
          onClose={() => setShowModelModal(false)}
          onSubmit={(event) => perform(() => createModel(event))}
        />
      )}
      {showPolicyModal && (
        <Modal title="Create a promotion policy" subtitle="Policies are evaluated before a model can be approved." onClose={() => setShowPolicyModal(false)}>
          <form className="form-stack" onSubmit={(event) => perform(() => createPolicy(event))}>
            <Field label="Policy name"><input name="policy_key" required placeholder="minimum-quality" /></Field>
            <Field label="Minimum accuracy"><input name="minimum_accuracy" type="number" min="0" max="1" step="0.01" defaultValue="0.8" required /></Field>
            <label className="checkbox-field"><input type="checkbox" name="verified_artifact" defaultChecked /><span>Require a verified model artifact</span></label>
            <ModalActions onCancel={() => setShowPolicyModal(false)} busy={busy} action="Save policy" />
          </form>
        </Modal>
      )}
      {showIdentityModal && (
        <Modal title="API identity" subtitle="The development adapter uses an actor subject. Production deployments may also require a bearer token." onClose={() => setShowIdentityModal(false)}>
          <form className="form-stack" onSubmit={saveIdentity}>
            <Field label="Actor subject"><input name="subject" required maxLength={255} defaultValue={subject} /></Field>
            <Field label="Bearer token (optional)"><input name="token" type="password" autoComplete="new-password" defaultValue={token} placeholder="Only needed when production auth is enabled" /></Field>
            <p className="form-hint"><LockKeyhole size={14} /> Credentials are stored in this browser only.</p>
            <ModalActions onCancel={() => setShowIdentityModal(false)} busy={false} action="Save identity" />
          </form>
        </Modal>
      )}
    </div>
  );
}

function Onboarding({
  loading,
  hasOrganization,
  onCreateOrganization,
  onCreateProject,
  projects,
  onSelectProject,
}: {
  loading: boolean;
  hasOrganization: boolean;
  onCreateOrganization: () => void;
  onCreateProject: () => void;
  projects: Project[];
  onSelectProject: (id: string) => void;
}) {
  return (
    <section className="onboarding">
      <div className="onboarding-glow" />
      <div className="eyebrow"><Sparkles size={14} /> YOUR MODEL WORKSPACE</div>
      <h1>From data to<br /><span>production-ready models.</span></h1>
      <p className="onboarding-intro">A single control room for dataset lineage, reproducible training runs, artifact tracking, and model promotion.</p>
      {loading ? (
        <div className="loading-inline"><LoaderCircle className="spin" size={18} /> Connecting to your workspace…</div>
      ) : (
        <div className="onboarding-steps">
          <div className={`setup-step ${hasOrganization ? "setup-done" : ""}`}><span>{hasOrganization ? <Check size={15} /> : "01"}</span><div><b>Set up an organization</b><small>Group teams and projects</small></div><button className="button button-secondary" onClick={onCreateOrganization}>{hasOrganization ? "Add another" : "Create organization"}</button></div>
          <div className={`setup-step ${projects.length ? "setup-done" : ""}`}><span>{projects.length ? <Check size={15} /> : "02"}</span><div><b>Create a project</b><small>Keep one model workflow organized</small></div><button className="button button-primary" disabled={!hasOrganization} onClick={onCreateProject}><Plus size={15} /> Create project</button></div>
          {projects.length > 0 && (
            <div className="existing-projects">
              <span>OR OPEN A PROJECT</span>
              {projects.map((project) => <button key={project.id} onClick={() => onSelectProject(project.id)}>{project.name}<ArrowUpRight size={14} /></button>)}
            </div>
          )}
        </div>
      )}
      <div className="onboarding-foot"><LockKeyhole size={13} /> Project-scoped access · Immutable data lineage · Isolated execution</div>
    </section>
  );
}

function Overview({
  project,
  organization,
  runs,
  datasets,
  pipelines,
  models,
  activeRuns,
  successRate,
  onOpenView,
  onSelectRun,
  onCreateProject,
}: {
  project?: Project;
  organization?: Organization;
  runs: Run[];
  datasets: Dataset[];
  pipelines: Pipeline[];
  models: ModelVersion[];
  activeRuns: number;
  successRate: string;
  onOpenView: (view: View) => void;
  onSelectRun: (run: Run) => void;
  onCreateProject: () => void;
}) {
  const recentRuns = runs.slice(0, 5);
  return (
    <>
      <div className="page-heading heading-row">
        <div><div className="eyebrow">WORKSPACE / {organization?.slug || "PROJECT"}</div><h1>{project?.name || "Workspace overview"}</h1><p>Your model development workflow at a glance.</p></div>
        <button className="button button-secondary" onClick={onCreateProject}><Plus size={16} /> New project</button>
      </div>
      <div className="hero-banner">
        <div className="hero-orbit orbit-one" /><div className="hero-orbit orbit-two" />
        <div className="hero-copy"><span className="hero-label"><span className="pulse-dot" /> FACTORY STATUS: READY</span><h2>Build with confidence.<br /><span>Ship with evidence.</span></h2><p>Every run, artifact, and model version stays connected to its source.</p></div>
        <div className="hero-graphic"><div className="graphic-line line-a" /><div className="graphic-line line-b" /><div className="graphic-node node-a"><Database size={16} /></div><div className="graphic-node node-b"><FlaskConical size={18} /></div><div className="graphic-node node-c"><Boxes size={17} /></div><div className="graphic-core"><Sparkles size={21} /></div></div>
      </div>
      <div className="stat-grid">
        <StatCard label="Total runs" value={runs.length} caption="In this project" icon={<Activity size={18} />} tone="blue" />
        <StatCard label="Active runs" value={activeRuns} caption="Queued or executing" icon={<Play size={18} />} tone="violet" />
        <StatCard label="Datasets" value={datasets.length} caption="Registered sources" icon={<Database size={18} />} tone="teal" />
        <StatCard label="Success rate" value={successRate} caption={`${models.length} model versions`} icon={<Gauge size={18} />} tone="amber" />
      </div>
      <div className="dashboard-grid">
        <section className="panel recent-panel">
          <div className="panel-header"><div><h3>Recent runs</h3><p>Execution activity for this project</p></div><button className="text-button" onClick={() => onOpenView("runs")}>View all <ArrowUpRight size={14} /></button></div>
          {recentRuns.length ? <RunTable runs={recentRuns} onSelect={onSelectRun} /> : <EmptyState icon={<Activity size={21} />} title="No runs yet" detail="Start a pipeline to see run activity here." actionLabel="Explore pipelines" onAction={() => onOpenView("pipelines")} />}
        </section>
        <section className="panel quick-panel">
          <div className="panel-header"><div><h3>Factory setup</h3><p>Get the pieces in place</p></div><span className="setup-progress">{[datasets.length > 0, pipelines.length > 0, runs.length > 0].filter(Boolean).length}/3</span></div>
          <QuickStart done={datasets.length > 0} title="Register your data" detail="Add a dataset and its first version." onClick={() => onOpenView("datasets")} icon={<Database size={17} />} />
          <QuickStart done={pipelines.length > 0} title="Define a pipeline" detail="Describe the steps that build your model." onClick={() => onOpenView("pipelines")} icon={<Layers3 size={17} />} />
          <QuickStart done={runs.length > 0} title="Run an experiment" detail="Execute and inspect a pipeline run." onClick={() => onOpenView("runs")} icon={<Rocket size={17} />} />
        </section>
      </div>
    </>
  );
}

function StatCard({ label, value, caption, icon, tone }: { label: string; value: string | number; caption: string; icon: ReactNode; tone: string }) {
  return <div className="stat-card"><div className={`stat-icon stat-${tone}`}>{icon}</div><div className="stat-label">{label}</div><div className="stat-value">{value}</div><div className="stat-caption">{caption}</div><div className="stat-sparkline"><span /><span /><span /><span /><span /><span /><span /></div></div>;
}

function QuickStart({ done, title, detail, onClick, icon }: { done: boolean; title: string; detail: string; onClick: () => void; icon: ReactNode }) {
  return <button className="quick-start" onClick={onClick}><span className={`quick-icon ${done ? "quick-done" : ""}`}>{done ? <Check size={16} /> : icon}</span><span className="quick-copy"><b>{title}</b><small>{detail}</small></span><ArrowUpRight size={15} className="quick-arrow" /></button>;
}

function DatasetsView({ datasets, projectId, busy, onError, onCreate, onAddVersion }: { datasets: Dataset[]; projectId: string; busy: boolean; onError: (error: Error) => void; onCreate: () => void; onAddVersion: (dataset: Dataset) => void }) {
  const [selected, setSelected] = useState<string | null>(null);
  const [versions, setVersions] = useState<Record<string, { id: string; version: string; manifest_object_key: string; size_bytes: number; status: string }[]>>({});
  useEffect(() => {
    if (!selected || !projectId) return;
    api<{ id: string; version: string; manifest_object_key: string; size_bytes: number; status: string }[]>(`/v1/projects/${projectId}/datasets/${selected}/versions`)
      .then((items) => setVersions((current) => ({ ...current, [selected]: items })))
      .catch(onError);
  }, [selected, projectId, onError]);
  return (
    <>
      <PageHeading eyebrow="DATA MANAGEMENT" title="Datasets" detail="Versioned, immutable inputs for reproducible model training." action={<button className="button button-primary" onClick={onCreate}><Plus size={16} /> Register dataset</button>} />
      {datasets.length === 0 ? <EmptyState icon={<Database size={22} />} title="No datasets registered" detail="Create a dataset record, then register a version with its manifest location and SHA-256 checksum." actionLabel="Register your first dataset" onAction={onCreate} /> : (
        <div className="dataset-list">{datasets.map((dataset) => (
          <article className={`dataset-card ${selected === dataset.id ? "dataset-expanded" : ""}`} key={dataset.id}>
            <button className="dataset-main" onClick={() => setSelected(selected === dataset.id ? null : dataset.id)}>
              <span className="dataset-icon"><Database size={19} /></span><span className="dataset-main-copy"><b>{dataset.name}</b><small>{dataset.description || "No description"} · Created {formatDate(dataset.created_at)}</small></span><span className={statusClass(dataset.status)}>{dataset.status}</span><ChevronDown size={16} className="dataset-chevron" />
            </button>
            {selected === dataset.id && <div className="dataset-versions"><div className="subsection-title">VERSIONS <button className="button button-quiet button-small" disabled={busy} onClick={() => onAddVersion(dataset)}><Plus size={14} /> Add version</button></div>{(versions[dataset.id] || []).length === 0 ? <p className="muted-copy">No versions registered yet.</p> : (versions[dataset.id] || []).map((version) => <div className="version-row" key={version.id}><span className="version-badge">{version.version}</span><code>{version.manifest_object_key}</code><span>{version.size_bytes.toLocaleString()} bytes</span><span className={statusClass(version.status)}>{version.status}</span></div>)}</div>}
          </article>
        ))}</div>
      )}
    </>
  );
}

function PipelinesView({ pipelines, busy, onCreate, onRun }: { pipelines: Pipeline[]; busy: boolean; onCreate: () => void; onRun: (pipeline: Pipeline) => void }) {
  return (
    <>
      <PageHeading eyebrow="MODEL DEVELOPMENT" title="Pipelines" detail="Reusable, immutable definitions for your model workflows." action={<button className="button button-primary" onClick={onCreate}><Plus size={16} /> New pipeline</button>} />
      {pipelines.length === 0 ? <EmptyState icon={<Layers3 size={22} />} title="No pipelines yet" detail="Create a pipeline definition and use it to start your first reproducible run." actionLabel="Create pipeline" onAction={onCreate} /> : (
        <div className="pipeline-grid">{pipelines.map((pipeline) => (
          <article className="pipeline-card" key={pipeline.id}>
            <div className="pipeline-card-top"><span className="pipeline-icon"><Layers3 size={18} /></span><span className={statusClass(pipeline.status)}>{pipeline.status}</span></div>
            <h3>{pipeline.name}</h3><p>{pipeline.definition.steps?.length || 0} execution steps · Created {formatDate(pipeline.created_at)}</p>
            <div className="pipeline-steps">{(pipeline.definition.steps || []).slice(0, 4).map((step, index) => <span className="pipeline-step" key={`${pipeline.id}-${step.key}`}><span>{String(index + 1).padStart(2, "0")}</span>{step.key}</span>)}</div>
            <div className="pipeline-card-footer"><code title={pipeline.definition_sha256}>{shortId(pipeline.definition_sha256)}…</code><button className="button button-primary button-small" onClick={() => onRun(pipeline)} disabled={busy}><Play size={14} /> Run pipeline</button></div>
          </article>
        ))}</div>
      )}
    </>
  );
}

function RunsView({ runs, selectedRun, artifacts, busy, onSelect, onCancel, onRetry, onDownload }: { runs: Run[]; selectedRun: Run | null; artifacts: Artifact[]; busy: boolean; onSelect: (run: Run | null) => void; onCancel: (run: Run) => void; onRetry: (run: Run) => void; onDownload: (artifact: Artifact) => void }) {
  return (
    <>
      <PageHeading eyebrow="EXECUTION CONTROL" title="Runs" detail="Monitor training jobs, inspect attempt history, and retrieve artifacts." action={<span className="live-tag"><span className="pulse-dot" /> LIVE UPDATES</span>} />
      <div className={`runs-layout ${selectedRun ? "runs-layout-detail" : ""}`}>
        <section className="panel runs-panel"><div className="panel-header"><div><h3>Run history</h3><p>{runs.length} runs in the selected project</p></div><Search size={16} className="muted-icon" /></div>
          {runs.length ? <RunTable runs={runs} onSelect={onSelect} selectedId={selectedRun?.id} /> : <EmptyState icon={<Activity size={21} />} title="No runs to show" detail="Start a pipeline to create the first execution." />}
        </section>
        {selectedRun && <RunDetail run={selectedRun} artifacts={artifacts} busy={busy} onCancel={() => onCancel(selectedRun)} onRetry={() => onRetry(selectedRun)} onDownload={onDownload} onClose={() => onSelect(null)} />}
      </div>
    </>
  );
}

function RunTable({ runs, onSelect, selectedId }: { runs: Run[]; onSelect: (run: Run) => void; selectedId?: string }) {
  return <div className="table-scroll"><table className="data-table"><thead><tr><th>PIPELINE / RUN</th><th>STATUS</th><th>STARTED</th><th>RUN ID</th></tr></thead><tbody>{runs.map((run) => <tr key={run.id} className={selectedId === run.id ? "row-selected" : ""} onClick={() => onSelect(run)}><td><b>{run.pipeline_name || "Pipeline run"}</b><small>Run created {formatDate(run.created_at)}</small></td><td><span className={statusClass(run.status)}><span className="status-dot" />{run.status.replaceAll("_", " ")}</span></td><td>{formatDate(run.started_at || run.created_at)}</td><td><code>{shortId(run.id)}</code></td></tr>)}</tbody></table></div>;
}

function RunDetail({ run, artifacts, busy, onCancel, onRetry, onDownload, onClose }: { run: Run; artifacts: Artifact[]; busy: boolean; onCancel: () => void; onRetry: () => void; onDownload: (artifact: Artifact) => void; onClose: () => void }) {
  const currentAttempt: RunAttempt | undefined = run.attempts?.[0];
  const canCancel = ["queued", "leased", "running"].includes(run.status);
  const canRetry = ["failed", "timed_out"].includes(run.status);
  return <aside className="run-detail panel"><div className="run-detail-header"><div><span className="eyebrow">RUN INSPECTOR</span><h3>{run.pipeline_name}</h3></div><button className="icon-button" onClick={onClose} aria-label="Close run details"><X size={17} /></button></div><div className="run-id-line"><code>{run.id}</code><span className={statusClass(run.status)}>{run.status.replaceAll("_", " ")}</span></div><div className="detail-grid"><div><small>Created</small><b>{formatDate(run.created_at)}</b></div><div><small>Started</small><b>{formatDate(run.started_at)}</b></div><div><small>Finished</small><b>{formatDate(run.finished_at)}</b></div><div><small>Attempt</small><b>{currentAttempt ? `#${currentAttempt.attempt_number}` : "—"}</b></div></div>
    <div className="detail-section"><div className="subsection-title">ATTEMPT STATUS</div>{currentAttempt ? <div className="attempt-card"><span className={statusClass(currentAttempt.status)}>{currentAttempt.status}</span><div><small>Worker</small><code>{currentAttempt.worker_id || "Waiting for worker"}</code></div><div><small>Last heartbeat</small><span>{formatDate(currentAttempt.heartbeat_at)}</span></div></div> : <p className="muted-copy">Attempt information is not available.</p>}</div>
    {currentAttempt?.steps && currentAttempt.steps.length > 0 && <div className="detail-section"><div className="subsection-title">PIPELINE STEPS <span>{currentAttempt.steps.length}</span></div><div className="step-list">{currentAttempt.steps.map((step) => <div className="step-row" key={step.id}><span className="step-order">{String(step.sequence + 1).padStart(2, "0")}</span><span className="step-key">{step.key}<small>{step.type}{step.exit_code !== null ? ` · exit ${step.exit_code}` : ""}</small></span><span className={statusClass(step.status)}>{step.status}</span></div>)}</div></div>}
    <div className="detail-section"><div className="subsection-title">ARTIFACTS <span>{artifacts.length}</span></div>{artifacts.length ? artifacts.map((artifact) => <div className="artifact-row" key={artifact.id}><span className="artifact-icon"><FileStack size={15} /></span><span className="artifact-name"><b>{artifact.name}</b><small>{artifact.kind} · {(artifact.size_bytes / 1024).toFixed(1)} KB</small></span><button className="icon-button" onClick={() => onDownload(artifact)} title="Download artifact"><ArrowDownToLine size={16} /></button></div>) : <p className="muted-copy">No artifacts have been attached to this run.</p>}</div>
    <div className="detail-actions">{canCancel && <button className="button button-danger" disabled={busy} onClick={onCancel}><XCircle size={15} /> Cancel run</button>}{canRetry && <button className="button button-primary" disabled={busy} onClick={onRetry}><RefreshCw size={15} /> Retry run</button>}</div>
  </aside>;
}

function ModelsView({
  models,
  runs,
  busy,
  onCreate,
  onAction,
}: {
  models: ModelVersion[];
  runs: Run[];
  busy: boolean;
  onCreate: () => void;
  onAction: (
    model: ModelVersion,
    action: "evaluate" | "approve" | "reject" | "retire",
    metrics?: Record<string, unknown>,
  ) => void;
}) {
  const [accuracy, setAccuracy] = useState<Record<string, string>>({});
  return (
    <>
      <PageHeading
        eyebrow="MODEL GOVERNANCE"
        title="Model registry"
        detail="Track model versions from source run through policy evaluation and release."
        action={
          <button
            className="button button-primary"
            onClick={onCreate}
            disabled={!runs.some((run) => run.status === "succeeded")}
          >
            <Plus size={16} /> Register model
          </button>
        }
      />
      {models.length === 0 ? (
        <EmptyState
          icon={<Boxes size={22} />}
          title="Your registry is empty"
          detail="Register a verified artifact from a successful run to start tracking model versions."
          actionLabel="Register model version"
          onAction={onCreate}
        />
      ) : (
        <div className="registry-list">
          {models.map((model) => (
            <article className="registry-card" key={model.id}>
              <div className="registry-symbol"><Boxes size={20} /></div>
              <div className="registry-info">
                <div className="registry-name">
                  {model.name}<span className="version-badge">{model.version}</span>
                </div>
                <div className="registry-meta">
                  {model.model_format} · source run <code>{shortId(model.source_run_id)}</code>
                </div>
                <div className="registry-meta">Artifact <code>{shortId(model.artifact_id)}</code></div>
                {Object.keys(model.metrics || {}).length > 0 && (
                  <div className="metric-chips">
                    {Object.entries(model.metrics).map(([key, value]) => (
                      <span key={key}>{key}: <b>{String(value)}</b></span>
                    ))}
                  </div>
                )}
              </div>
              <div className="registry-actions">
                <span className={statusClass(model.status)}>{model.status}</span>
                {["draft", "candidate"].includes(model.status) && (
                  <label className="accuracy-input">
                    Accuracy
                    <input
                      type="number"
                      min="0"
                      max="1"
                      step="0.001"
                      placeholder="0.95"
                      value={accuracy[model.id] || ""}
                      onChange={(event) =>
                        setAccuracy((values) => ({ ...values, [model.id]: event.target.value }))
                      }
                    />
                  </label>
                )}
                <div className="model-buttons">
                  {["draft", "candidate"].includes(model.status) && (
                    <button
                      className="button button-quiet button-small"
                      disabled={busy}
                      onClick={() =>
                        onAction(
                          model,
                          "evaluate",
                          accuracy[model.id]
                            ? { ...model.metrics, accuracy: Number(accuracy[model.id]) }
                            : model.metrics,
                        )
                      }
                    >
                      Evaluate
                    </button>
                  )}
                  {model.status === "candidate" && (
                    <button className="button button-primary button-small" disabled={busy} onClick={() => onAction(model, "approve")}>Approve</button>
                  )}
                  {["candidate", "approved"].includes(model.status) && (
                    <button className="button button-quiet button-small" disabled={busy} onClick={() => onAction(model, "reject")}>Reject</button>
                  )}
                  {model.status === "approved" && (
                    <button className="button button-quiet button-small" disabled={busy} onClick={() => onAction(model, "retire")}>Retire</button>
                  )}
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </>
  );
}

function PoliciesView({
  policies,
  busy,
  onCreate,
  onOpenDocs,
}: {
  policies: Policy[];
  busy: boolean;
  onCreate: () => void;
  onOpenDocs: () => void;
}) {
  return (
    <>
      <PageHeading eyebrow="MODEL GOVERNANCE" title="Policies" detail="Define the quality gates required before a model can be promoted." action={<button className="button button-primary" onClick={onCreate}><Plus size={16} /> New policy</button>} />
      <div className="policy-layout">
        <section className="panel policy-panel">
          <div className="policy-illustration"><ShieldCheck size={24} /></div>
          <div className="eyebrow">PROMOTION GUARDRAILS</div>
          <h2>Make every release earn its place.</h2>
          <p>Set measurable requirements such as minimum accuracy and verified artifacts. Policy decisions are recorded with model lineage and evaluation evidence.</p>
          <button className="button button-primary" onClick={onCreate} disabled={busy}><Plus size={15} /> Create promotion policy</button>
        </section>
        <section className="policy-aside">
          <div className="policy-aside-card"><span className="policy-check"><Check size={16} /></span><div><b>Versioned decisions</b><small>Every evaluation records the active policy snapshot.</small></div></div>
          <div className="policy-aside-card"><span className="policy-check"><Archive size={16} /></span><div><b>Immutable lineage</b><small>Source run and verified artifact remain connected.</small></div></div>
          <button className="text-button policy-docs" onClick={onOpenDocs}>Review API policy operations <ArrowUpRight size={14} /></button>
        </section>
      </div>
      <section className="panel policy-list">
        <div className="panel-header"><div><h3>Project policies</h3><p>Active promotion and evaluation rules</p></div><span className="setup-progress">{policies.length} total</span></div>
        {policies.length === 0 ? <p className="muted-copy">No policies are configured. The current backend default allows candidate models to be approved.</p> : policies.map((policy) => (
          <article className="policy-row" key={policy.id}>
            <span className="policy-check"><ShieldCheck size={15} /></span>
            <div className="policy-row-copy"><b>{policy.policy_key}</b><small>{policy.scope} · {Object.entries(policy.policy).map(([key, value]) => `${key}: ${String(value)}`).join(" · ")}</small></div>
            <span className={statusClass(policy.status)}>{policy.status}</span>
          </article>
        ))}
      </section>
    </>
  );
}

function ArtifactsView({
  artifacts,
  runs,
  busy,
  onUpload,
  onDownload,
}: {
  artifacts: Artifact[];
  runs: Run[];
  busy: boolean;
  onUpload: (event: FormEvent<HTMLFormElement>) => void;
  onDownload: (artifact: Artifact) => void;
}) {
  return (
    <>
      <PageHeading eyebrow="ARTIFACT LINEAGE" title="Artifacts" detail="Upload, verify, and retrieve files connected to your model runs." />
      <div className="artifact-workspace">
        <section className="panel artifact-upload-panel">
          <div className="panel-header"><div><h3>Upload an artifact</h3><p>Files are checksum-verified and limited to 50 MiB.</p></div><span className="artifact-upload-mark"><ArrowDownToLine size={17} /></span></div>
          <form className="form-stack" onSubmit={onUpload}>
            <Field label="Artifact type">
              <select name="kind" defaultValue="model">
                <option value="model">Model</option><option value="dataset">Dataset</option><option value="checkpoint">Checkpoint</option><option value="other">Other</option>
              </select>
            </Field>
            <Field label="Attach to run (optional)">
              <select name="run_id" defaultValue=""><option value="">Project-level artifact</option>{runs.map((run) => <option value={run.id} key={run.id}>{run.pipeline_name} · {shortId(run.id)}</option>)}</select>
            </Field>
            <Field label="Choose file"><input name="file" type="file" required /></Field>
            <button type="submit" className="button button-primary" disabled={busy}><ArrowDownToLine size={15} /> Upload and verify</button>
          </form>
        </section>
        <section className="panel artifact-list-panel">
          <div className="panel-header"><div><h3>Project artifacts</h3><p>Verified output files and registered objects</p></div><span className="setup-progress">{artifacts.length}</span></div>
          {artifacts.length === 0 ? <EmptyState icon={<FileStack size={21} />} title="No artifacts yet" detail="Upload a file or run a pipeline to collect logs and outputs." /> : (
            <div className="artifact-list">{artifacts.map((artifact) => <div className="artifact-row artifact-list-row" key={artifact.id}><span className="artifact-icon"><FileStack size={16} /></span><span className="artifact-name"><b>{artifact.name}</b><small>{artifact.kind} · {artifact.run_id ? `run ${shortId(artifact.run_id)}` : "project file"} · {(artifact.size_bytes / 1024).toFixed(1)} KB</small></span><span className={statusClass(artifact.status)}>{artifact.status}</span><button className="icon-button" onClick={() => onDownload(artifact)} title="Download artifact"><ArrowDownToLine size={16} /></button></div>)}</div>
          )}
        </section>
      </div>
    </>
  );
}

function ModelFormModal({ runs, projectId, busy, onClose, onSubmit }: { runs: Run[]; projectId: string; busy: boolean; onClose: () => void; onSubmit: (event: FormEvent<HTMLFormElement>) => void }) {
  const [runId, setRunId] = useState(runs[0]?.id || "");
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [artifactError, setArtifactError] = useState("");
  useEffect(() => {
    if (!runId) return;
    api<Artifact[]>(`/v1/projects/${projectId}/runs/${runId}/artifacts`)
      .then((items) => {
        setArtifacts(items.filter((artifact) => artifact.status === "verified"));
        setArtifactError("");
      })
      .catch((error: Error) => setArtifactError(error.message));
  }, [projectId, runId]);
  return <Modal title="Register a model version" subtitle="Choose a verified artifact produced by a successful source run." onClose={onClose}>
    {runs.length === 0 ? <EmptyState icon={<Clock3 size={20} />} title="No successful runs yet" detail="Run a pipeline successfully before registering a model." /> : (
      <form className="form-stack" onSubmit={onSubmit}>
        <Field label="Model name"><input name="name" required placeholder="churn-classifier" /></Field>
        <div className="form-grid"><Field label="Version"><input name="version" required placeholder="1.0.0" /></Field><Field label="Model format"><input name="model_format" required placeholder="onnx, pytorch, sklearn…" /></Field></div>
        <Field label="Source run"><select name="source_run_id" value={runId} onChange={(event) => setRunId(event.target.value)}>{runs.map((run) => <option value={run.id} key={run.id}>{run.pipeline_name} · {shortId(run.id)}</option>)}</select></Field>
        <Field label="Verified artifact"><select name="artifact_id" required disabled={!artifacts.length}><option value="">Select an artifact</option>{artifacts.map((artifact) => <option value={artifact.id} key={artifact.id}>{artifact.name} · {artifact.kind}</option>)}</select></Field>
        {artifactError && <p className="form-error">{artifactError}</p>}
        {!artifactError && artifacts.length === 0 && <p className="form-hint">The selected run has no verified artifacts yet.</p>}
        <ModalActions onCancel={onClose} busy={busy || !artifacts.length} action="Register draft" />
      </form>
    )}
  </Modal>;
}

function PageHeading({ eyebrow, title, detail, action }: { eyebrow: string; title: string; detail: string; action?: ReactNode }) {
  return <div className="page-heading heading-row"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{detail}</p></div>{action}</div>;
}

function EmptyState({ icon, title, detail, actionLabel, onAction }: { icon: ReactNode; title: string; detail: string; actionLabel?: string; onAction?: () => void }) {
  return <div className="empty-state"><div className="empty-icon">{icon}</div><h3>{title}</h3><p>{detail}</p>{actionLabel && onAction && <button className="button button-secondary" onClick={onAction}><Plus size={15} /> {actionLabel}</button>}</div>;
}

function Modal({ title, subtitle, children, onClose, wide = false }: { title: string; subtitle: string; children: ReactNode; onClose: () => void; wide?: boolean }) {
  return <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}><section className={`modal ${wide ? "modal-wide" : ""}`} role="dialog" aria-modal="true" aria-label={title}><div className="modal-header"><div><h2>{title}</h2><p>{subtitle}</p></div><button className="icon-button" onClick={onClose} aria-label="Close dialog"><X size={18} /></button></div>{children}</section></div>;
}

function WorkspacePickerModal({
  organizations,
  projects,
  organizationId,
  projectId,
  onOrganizationChange,
  onProjectChange,
  onCreateOrganization,
  onCreateProject,
  onClose,
}: {
  organizations: Organization[];
  projects: Project[];
  organizationId: string;
  projectId: string;
  onOrganizationChange: (id: string) => void;
  onProjectChange: (id: string) => void;
  onCreateOrganization: () => void;
  onCreateProject: () => void;
  onClose: () => void;
}) {
  return (
    <Modal title="Switch workspace" subtitle="Choose the organization and project you want to work in." onClose={onClose}>
      <div className="form-stack">
        <Field label="Organization">
          <select value={organizationId} onChange={(event) => onOrganizationChange(event.target.value)}>
            {organizations.map((organization) => <option value={organization.id} key={organization.id}>{organization.name}</option>)}
          </select>
        </Field>
        <div className="workspace-picker-projects">
          <div className="subsection-title">PROJECTS <button className="text-button" onClick={onCreateProject}><Plus size={13} /> New</button></div>
          {projects.length === 0 ? <p className="muted-copy">No projects in this organization yet.</p> : projects.map((project) => (
            <button className={`workspace-project-option ${project.id === projectId ? "workspace-project-selected" : ""}`} key={project.id} onClick={() => onProjectChange(project.id)}>
              <span className="workspace-project-icon"><Layers3 size={15} /></span><span><b>{project.name}</b><small>{project.slug}</small></span>{project.id === projectId && <Check size={15} />}
            </button>
          ))}
        </div>
        <div className="modal-actions"><button className="button button-quiet" onClick={onCreateOrganization}><Plus size={14} /> New organization</button><button className="button button-secondary" onClick={onClose}>Close</button></div>
      </div>
    </Modal>
  );
}

function NameSlugForm({ onSubmit, entity, busy }: { onSubmit: (event: FormEvent<HTMLFormElement>) => void; entity: "organization" | "project"; busy: boolean }) {
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [slugEdited, setSlugEdited] = useState(false);
  return <form className="form-stack" onSubmit={onSubmit}><Field label={`${entity === "organization" ? "Organization" : "Project"} name`}><input name="name" required maxLength={200} value={name} onChange={(event) => { setName(event.target.value); if (!slugEdited) setSlug(slugify(event.target.value)); }} placeholder={entity === "organization" ? "Acme AI" : "Fraud detection"} /></Field><Field label="URL slug"><input name="slug" required minLength={2} maxLength={100} pattern="[a-z0-9]+(?:-[a-z0-9]+)*" value={slug} onChange={(event) => { setSlugEdited(true); setSlug(event.target.value); }} placeholder="lowercase-with-dashes" /><small>Lowercase letters, numbers, and dashes.</small></Field><ModalActions onCancel={() => undefined} busy={busy} action={`Create ${entity}`} hideCancel /></form>;
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="field"><span>{label}</span>{children}</label>;
}

function ModalActions({ onCancel, busy, action, hideCancel = false }: { onCancel: () => void; busy: boolean; action: string; hideCancel?: boolean }) {
  return <div className="modal-actions">{!hideCancel && <button type="button" className="button button-secondary" onClick={onCancel}>Cancel</button>}<button type="submit" className="button button-primary" disabled={busy}>{busy && <LoaderCircle className="spin" size={15} />}{action}</button></div>;
}

export default App;
