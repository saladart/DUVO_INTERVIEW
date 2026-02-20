type AgentStatus = "idle" | "running" | "error";
type MessageRole = "user" | "agent";

interface Message {
  role: MessageRole;
  text: string;
}

interface ActivityEntry {
  type: string;
  text: string;
  artifactUrl?: string;
}

interface AgentStep {
  type: string;
  content: string;
}

interface ScrapeResult {
  csv_file: string;
  total_items: number;
}

interface AgentApiResponse {
  final_response: string;
  steps: AgentStep[];
  scrape_result: ScrapeResult | null;
}

interface AppState {
  messages: Message[];
  activity: ActivityEntry[];
}

const BACKEND_BASE_URL = "http://localhost:8000";
const DEFAULT_LIMIT_PER_SOURCE = 3;

const form = mustGetElement<HTMLFormElement>("chat-form");
const instructionsInput = mustGetElement<HTMLTextAreaElement>("instructions");
const sendBtn = mustGetElement<HTMLButtonElement>("send-btn");
const messagesEl = mustGetElement<HTMLDivElement>("messages");
const activityFeedEl = mustGetElement<HTMLDivElement>("activity-feed");
const statusEl = mustGetElement<HTMLSpanElement>("agent-status");

const state: AppState = {
  messages: [
    {
      role: "agent",
      text: "Ready. Send instructions and I will call the Python FastAPI backend.",
    },
  ],
  activity: [],
};

renderMessages();
renderActivity();

form.addEventListener("submit", async (event: SubmitEvent) => {
  event.preventDefault();
  const instructions = instructionsInput.value.trim();
  if (!instructions) return;

  pushMessage("user", instructions);
  instructionsInput.value = "";
  setStatus("running", "Running");
  setSending(true);

  try {
    const response = await runAgentRequest(instructions);
    response.steps.forEach((entry) => pushActivity(entry.type, entry.content));

    if (response.scrape_result) {
      const fileName = extractArtifactName(response.scrape_result.csv_file);
      const artifactUrl = fileName
        ? `${BACKEND_BASE_URL}/api/tools/artifacts/${encodeURIComponent(fileName)}`
        : undefined;

      pushActivity(
        "csv_export",
        `Saved ${response.scrape_result.total_items} rows to ${response.scrape_result.csv_file}`,
        artifactUrl,
      );
    }

    pushMessage("agent", response.final_response || "Task completed.");
    setStatus("idle", "Idle");
  } catch (error) {
    const message = error instanceof Error ? error.message : "Agent failed to process request.";
    pushActivity("error", message);
    pushMessage("agent", `Backend error: ${message}`);
    setStatus("error", "Error");
  } finally {
    setSending(false);
  }
});

function mustGetElement<T extends HTMLElement>(id: string): T {
  const element = document.getElementById(id);
  if (!element) {
    throw new Error(`Missing required element with id '${id}'.`);
  }
  return element as T;
}

function setSending(isSending: boolean): void {
  sendBtn.disabled = isSending;
  instructionsInput.disabled = isSending;
}

function setStatus(type: AgentStatus, label: string): void {
  statusEl.className = `status ${type}`;
  statusEl.textContent = label;
}

function pushMessage(role: MessageRole, text: string): void {
  state.messages.push({ role, text });
  renderMessages();
}

function pushActivity(type: string, text: string, artifactUrl?: string): void {
  state.activity.push({ type, text, artifactUrl });
  renderActivity();
}

function renderMessages(): void {
  messagesEl.innerHTML = "";

  state.messages.forEach((message) => {
    const wrapper = document.createElement("article");
    wrapper.className = `message ${message.role}`;

    const role = document.createElement("div");
    role.className = "message-role";
    role.textContent = message.role;

    const body = document.createElement("div");
    body.className = "message-body";

    if (message.role === "agent") {
      body.innerHTML = markdownToHtml(message.text);
    } else {
      body.textContent = message.text;
    }

    wrapper.appendChild(role);
    wrapper.appendChild(body);
    messagesEl.appendChild(wrapper);
  });

  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function renderActivity(): void {
  activityFeedEl.innerHTML = "";

  if (!state.activity.length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "No activity yet. Submit instructions to inspect agent behavior.";
    activityFeedEl.appendChild(empty);
    return;
  }

  state.activity
    .slice()
    .reverse()
    .forEach((item) => {
      const block = document.createElement("article");
      block.className = "activity-item";

      const type = document.createElement("div");
      type.className = "activity-type";
      type.textContent = item.type;

      const text = document.createElement("div");
      text.className = "activity-text";
      text.textContent = item.text;

      block.appendChild(type);
      block.appendChild(text);

      if (item.artifactUrl) {
        const button = document.createElement("a");
        button.className = "artifact-button";
        button.textContent = "Download artifact";
        button.href = item.artifactUrl;
        button.target = "_blank";
        button.rel = "noreferrer";
        block.appendChild(button);
      }

      activityFeedEl.appendChild(block);
    });
}

async function runAgentRequest(instructions: string): Promise<AgentApiResponse> {
  const response = await fetch(`${BACKEND_BASE_URL}/api/agent/run`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      instructions,
      limit_per_source: DEFAULT_LIMIT_PER_SOURCE,
    }),
  });

  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(errorText || `Request failed with status ${response.status}`);
  }

  return (await response.json()) as AgentApiResponse;
}

function extractArtifactName(pathValue: string): string {
  const normalized = pathValue.replace(/\\/g, "/");
  const parts = normalized.split("/").filter(Boolean);
  return parts.length ? parts[parts.length - 1] : "";
}

function markdownToHtml(markdown: string): string {
  const lines = escapeHtml(markdown).split(/\r?\n/);
  let html = "";
  let inList = false;

  lines.forEach((line) => {
    const trimmed = line.trim();

    if (trimmed.startsWith("- ")) {
      if (!inList) {
        html += "<ul>";
        inList = true;
      }
      html += `<li>${applyInlineMarkdown(trimmed.slice(2))}</li>`;
      return;
    }

    if (inList) {
      html += "</ul>";
      inList = false;
    }

    if (!trimmed) {
      return;
    }

    if (trimmed.startsWith("### ")) {
      html += `<h3>${applyInlineMarkdown(trimmed.slice(4))}</h3>`;
      return;
    }

    if (trimmed.startsWith("## ")) {
      html += `<h2>${applyInlineMarkdown(trimmed.slice(3))}</h2>`;
      return;
    }

    if (trimmed.startsWith("# ")) {
      html += `<h1>${applyInlineMarkdown(trimmed.slice(2))}</h1>`;
      return;
    }

    html += `<p>${applyInlineMarkdown(trimmed)}</p>`;
  });

  if (inList) {
    html += "</ul>";
  }

  return html;
}

function applyInlineMarkdown(value: string): string {
  return value
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>")
    .replace(
      /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,
      '<a href="$2" target="_blank" rel="noreferrer">$1</a>',
    );
}

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/\"/g, "&quot;")
    .replace(/'/g, "&#39;");
}
