/*
 * Dashboard cards of the Xiaomi Home Websocket integration.
 *
 * The integration loads this file by itself. It has no dependencies and no
 * build step. Entities are found by their domain and translation key, which are
 * the same in every installation, so renamed entities work, too.
 */

// Home Assistant replaces the registry of custom elements while it starts. Cards
// that are defined before that are lost, so wait for its first own element.
await customElements.whenDefined("home-assistant");

{
  const PLATFORM = "xiaomi";
  const REFRESH_MS = 30000;
  const REACTION_MS = 12000; // for the vacuum to report what a command did
  const DUE_DAYS = 5;
  const CLEANED = 0.5; // the app counts a room as cleaned from this share on
  const MAP_HEIGHT = 360;

  // busy: label while waiting for the vacuum. Without it, nothing changes that
  // would be worth waiting for.
  const ACTIONS = {
    clean: { icon: "mdi:play", label: "Clean everything", busy: "Starting" },
    resume: { icon: "mdi:play", label: "Resume", busy: "Resuming", service: "start" },
    pause: { icon: "mdi:pause", label: "Pause", busy: "Pausing", service: "pause" },
    stop: { icon: "mdi:stop", label: "Stop", busy: "Stopping", service: "stop" },
    dock: { icon: "mdi:home-import-outline", label: "Dock", busy: "Sending", service: "return_to_base" },
    find: { icon: "mdi:volume-high", label: "Find", service: "locate" },
  };
  const PASSES = ["Once", "Twice", "3 times"];
  const NO_MAP = {
    loading: "Loading the map",
    no_map: "The vacuum has no map to show yet. It appears after the next clean.",
    old_app: "Update the Xiaomi Home Websocket app to version 1.2.0 to see the map here.",
  };

  const esc = (value) =>
    String(value ?? "").replace(
      /[&<>"']/g,
      (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]
    );
  const icon = (name) => `<ha-icon icon="${name}" aria-hidden="true"></ha-icon>`;

  /** Everything that the cards show about one vacuum. */
  function readVacuum(hass, ids) {
    const state = hass.states[ids.vacuum];
    const attributes = state?.attributes || {};
    const number = (key) => {
      const value = parseFloat(hass.states[ids[key]]?.state);
      return Number.isNaN(value) ? null : value;
    };
    const phase = state?.state;
    return {
      connected: Boolean(state) && phase !== "unavailable",
      phase,
      ready: phase === "docked" || phase === "idle" || phase === "unknown",
      did: attributes.did,
      rooms: (attributes.rooms || []).map((room) => ({
        id: room.segment_id,
        name: room.name || `Room ${room.segment_id}`,
        cleaned: Date.parse(room.last_cleaned || ""),
      })),
      room: attributes.current_room,
      error: attributes.error,
      hint: attributes.error_hint,
      fan: attributes.fan_speed,
      fans: attributes.fan_speed_list || [],
      battery: number("sensor.battery"),
      area: number("sensor.cleaning_area"),
      minutes: number("sensor.cleaning_time"),
    };
  }

  function describe(vacuum) {
    const where = vacuum.room ? ` in ${vacuum.room}` : "";
    switch (vacuum.phase) {
      case "docked":
        return "Docked, ready to clean";
      case "cleaning":
        return vacuum.room ? `Cleaning, now${where}` : "Cleaning";
      case "paused":
        return `Paused${where}`;
      case "returning":
        return "On the way to the dock";
      case "error":
        return `Needs your help${where}`;
      case "idle":
        return `Stopped${where}`;
    }
    return "State unknown";
  }

  /** What the main button does with the chosen rooms. */
  function cleanLabel(rooms, chosen) {
    if (!chosen.length || chosen.length === rooms.length) return ACTIONS.clean.label;
    return chosen.length === 1 ? `Clean ${chosen[0].name}` : `Clean ${chosen.length} rooms`;
  }

  function daysAgo(time) {
    const day = (date) => Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / 86400000;
    return day(new Date()) - day(new Date(time));
  }

  const STYLE = `
    :host { display: block; --accent: var(--xiaomi-accent, #8e1838); --on-accent: #fff; --soft: #fae8ec; --tint: #f3c6d0;
      --warn: #7a4a00; --warn-soft: #fdefcf; --floor: #e4e8ef; --plain: #f1f3f6; --off: #7d838b; }
    :host([dark]) { --accent: var(--xiaomi-accent, #ff9fb4); --on-accent: #2b0510; --soft: #42222b; --tint: #6a2f40;
      --warn: #ffc861; --warn-soft: #45320f; --floor: #32363e; --plain: #26292f; --off: #6b7079; }
    * { box-sizing: border-box; }
    ha-card { height: 100%; color: var(--primary-text-color); font-size: 15px; line-height: 20px; --surface: var(--ha-card-background, var(--card-background-color, #fff)); }
    button { font: inherit; color: inherit; border: 0; background: none; padding: 0; margin: 0; text-align: inherit; cursor: pointer; -webkit-tap-highlight-color: transparent; }
    button:focus-visible, input:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
    button:disabled { cursor: default; opacity: .55; }
    button[aria-busy=true] { opacity: 1; }
    button[aria-busy=true] ha-icon { animation: pulse 1s ease-in-out infinite alternate; }
    @keyframes pulse { to { opacity: .25; } }
    @media (prefers-reduced-motion: reduce) { button[aria-busy=true] ha-icon { animation: none; } }
    .sub { display: block; font-size: 14px; color: var(--secondary-text-color); }
    .message { padding: 20px; }
    .body { padding: 20px; display: flex; flex-direction: column; gap: 18px; }

    .head { display: flex; justify-content: space-between; gap: 12px; width: 100%; }
    .head > span:first-child { min-width: 0; overflow-wrap: anywhere; }
    .title { display: block; font-size: 20px; line-height: 26px; font-weight: 500; }
    .battery { flex: none; height: 26px; display: flex; align-items: center; gap: 4px; font-weight: 500; }
    .battery ha-icon { --mdc-icon-size: 20px; color: var(--secondary-text-color); }
    .problem { display: flex; gap: 12px; align-items: center; background: var(--warn-soft); border-radius: 12px; padding: 12px 14px; font-size: 14px; }
    .problem ha-icon, .problem b { color: var(--warn); }
    .problem b { display: block; font-size: 15px; font-weight: 500; }

    .map { position: relative; margin: 0 auto; max-width: 100%; }
    .map svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
    .map path, .map polyline, .map circle { vector-effect: non-scaling-stroke; }
    .plain { fill: var(--plain); }
    .room { fill: var(--floor); stroke: var(--surface); stroke-width: 2px; stroke-linejoin: round; }
    .room.on { fill: var(--tint); }
    .pick .room { cursor: pointer; }
    .track { fill: none; stroke: var(--accent); stroke-width: 2px; stroke-opacity: .6; stroke-linecap: round; stroke-linejoin: round; }
    .robot { fill: var(--accent); stroke: var(--surface); stroke-width: 2.5px; }
    .robot.warn { fill: var(--warn); }
    .eye { fill: none; stroke: var(--surface); stroke-width: 2px; }
    .charger { fill: var(--secondary-text-color); stroke: var(--surface); stroke-width: 2px; }
    .top { pointer-events: none; }
    .pill { display: inline-flex; align-items: center; gap: 4px; padding: 2px 9px; border-radius: 12px; font-size: 13px; line-height: 20px; font-weight: 500; white-space: nowrap; background: var(--surface); color: var(--primary-text-color); }
    .pill.on { background: var(--accent); color: var(--on-accent); }
    .pill ha-icon { --mdc-icon-size: 14px; }
    .map .pill { position: absolute; transform: translate(-50%, -50%); }
    .map button.pill::after { content: ""; position: absolute; inset: -10px 0; }
    .chips { display: flex; flex-wrap: wrap; gap: 8px; }
    .chips .pill { min-height: 44px; padding: 0 14px; border-radius: 22px; }
    .chips .pill:not(.on) { background: var(--floor); }

    dl { margin: 0; display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); gap: 8px; }
    dt { font-size: 12px; line-height: 18px; color: var(--secondary-text-color); }
    dd { margin: 0; font-size: 20px; line-height: 28px; font-weight: 500; }
    fieldset { margin: 0; padding: 0; border: 0; min-width: 0; }
    legend { padding: 0; margin-bottom: 4px; font-size: 12px; line-height: 18px; color: var(--secondary-text-color); }
    .choice { display: flex; border-radius: 8px; background: var(--floor); }
    .choice button { flex: 1 1 auto; min-width: 0; min-height: 44px; padding: 0 6px; border-radius: 8px; font-size: 13px; line-height: 16px; font-weight: 500; text-align: center; }
    .choice button[aria-pressed=true] { background: var(--accent); color: var(--on-accent); }
    .passes { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
    .passes .choice button { min-width: 56px; }

    .actions { display: flex; gap: 8px; }
    .action { flex: 1 1 0; min-width: 0; min-height: 68px; padding: 10px 4px; border-radius: 12px; background: var(--soft); color: var(--accent); font-weight: 500; font-size: 14px; line-height: 18px;
      display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; text-align: center; overflow-wrap: anywhere; }
    .action.main { background: var(--accent); color: var(--on-accent); }
    .action.wide { flex-grow: 2; }

    .rows { display: flex; flex-direction: column; }
    .rows label { display: flex; align-items: center; gap: 12px; min-height: 56px; padding: 6px 0; border-top: 1px solid var(--divider-color, #e2e4e8); cursor: pointer; }
    .rows label > span { flex: 1; min-width: 0; font-weight: 500; overflow-wrap: anywhere; }
    .rows .sub { font-weight: 400; line-height: 18px; }
    .rows .due { color: var(--warn); }
    input { appearance: none; -webkit-appearance: none; flex: none; width: 48px; height: 28px; margin: 0; border-radius: 14px; cursor: pointer;
      background: radial-gradient(circle at 14px 14px, #fff 10px, transparent 10.5px) var(--off); }
    input:checked { background: radial-gradient(circle at 34px 14px, #fff 10px, transparent 10.5px) var(--accent); }
    :host([dark]) input:checked { background: radial-gradient(circle at 34px 14px, var(--on-accent) 10px, transparent 10.5px) var(--accent); }
    .full { min-height: 52px; padding: 8px 12px; border-radius: 12px; font-weight: 500; text-align: center; background: var(--accent); color: var(--on-accent); }

    .compact { padding: 14px; display: flex; align-items: center; gap: 12px; height: 100%; }
    .compact .info { flex: 1; min-width: 0; display: flex; align-items: center; gap: 12px; }
    .badge { width: 44px; height: 44px; flex: none; border-radius: 22px; display: grid; place-items: center; background: var(--soft); color: var(--accent); }
    .badge.warn { background: var(--warn-soft); color: var(--warn); }
    .compact b { display: block; font-size: 16px; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .compact .sub.warn { color: var(--warn); }
    .square { width: 48px; height: 48px; flex: none; border-radius: 12px; display: grid; place-items: center; background: var(--soft); color: var(--accent); }
  `;

  class XiaomiCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card></ha-card>`;
      this._card = this.shadowRoot.querySelector("ha-card");
      this._card.addEventListener("click", (event) => {
        const target = event.target.closest("[data-do]");
        if (!target || target.disabled || target.tagName === "INPUT") return;
        this._do(target.dataset.do, target.dataset.value);
      });
      this._card.addEventListener("change", (event) => {
        if (event.target.dataset.do) this._do(event.target.dataset.do, event.target.dataset.value);
      });
    }

    static getConfigForm() {
      return {
        schema: [
          { name: "device_id", selector: { device: { integration: PLATFORM } } },
          { name: "name", selector: { text: {} } },
        ],
        computeLabel: ({ name }) => ({ device_id: "Vacuum", name: "Name (optional)" })[name],
      };
    }

    static getStubConfig(hass) {
      const device = Object.values(hass?.entities || {}).find((e) => e.platform === PLATFORM)?.device_id;
      return device ? { device_id: device } : {};
    }

    getGridOptions() {
      return { columns: 12, min_columns: 9, rows: "auto" };
    }

    setConfig(config) {
      this._config = config || {};
      this._registry = undefined;
      this._render();
    }

    set hass(hass) {
      this._hass = hass;
      this._render();
    }

    connectedCallback() {
      this._timer = setInterval(() => this._render(), REFRESH_MS); // "Today" becomes "Yesterday"
      this._render();
    }

    disconnectedCallback() {
      clearInterval(this._timer);
      clearTimeout(this._pendingTimer);
      this._pending = undefined;
    }

    _findEntities() {
      const { entities } = this._hass;
      if (this._registry === entities) return;
      this._registry = entities;
      const own = Object.values(entities || {}).filter((entity) => entity.platform === PLATFORM);
      this._device = this._config.device_id || own.find((entity) => entity.device_id)?.device_id;
      this._ids = {};
      for (const entity of own) {
        if (entity.device_id !== this._device) continue;
        const domain = entity.entity_id.split(".")[0];
        const key = domain === "vacuum" ? domain : `${domain}.${entity.translation_key}`;
        this._ids[key] = entity.entity_id;
      }
    }

    _render() {
      if (!this._hass || !this._config) return;
      this._findEntities();
      this.toggleAttribute("dark", Boolean(this._hass.themes?.darkMode));
      let html;
      if (!this._ids.vacuum) {
        html = `<div class="message">${
          this._config.device_id
            ? "This vacuum wasn't found. Choose it again in the settings of this card."
            : "No vacuum found. Set up the Xiaomi Home Websocket integration first."
        }</div>`;
      } else {
        this._vacuum = readVacuum(this._hass, this._ids);
        // The vacuum has reacted to the last command.
        if (this._pending && this._vacuum.phase !== this._pending.phase) this._pending = undefined;
        html = this._content(this._vacuum);
      }
      if (html === this._html) return;
      this._html = html;
      const focused = this.shadowRoot.activeElement?.dataset.focus;
      this._card.innerHTML = html;
      if (focused) this._card.querySelector(`[data-focus="${focused}"]`)?.focus();
    }

    get _name() {
      const device = this._hass.devices?.[this._device];
      return this._config.name || device?.name_by_user || device?.name || "Vacuum";
    }

    /** The buttons that make sense now, the most important one first. */
    _actions(vacuum) {
      if (!vacuum.connected) return [];
      switch (vacuum.phase) {
        case "cleaning":
          return ["pause", "dock", "find"];
        case "paused":
        case "error":
          return ["resume", "dock", "find"];
        case "returning":
          return ["stop", "find"];
        case "docked":
          return ["clean", "find"];
      }
      return ["clean", "dock", "find"];
    }

    _button(action, { label = ACTIONS[action].label, style = "action", bare = false } = {}) {
      const pending = this._pending?.action === action;
      const shown = pending ? ACTIONS[action].busy : label;
      // Buttons that take each other's place keep the focus.
      const slot = ["resume", "pause", "stop"].includes(action) ? "clean" : action;
      return `<button type="button" class="${style}" data-do="${action}" data-focus="${slot}" ${this._pending ? "disabled" : ""}
        ${pending ? 'aria-busy="true"' : ""} ${bare ? `aria-label="${esc(shown)}" title="${esc(shown)}"` : ""}>${icon(ACTIONS[action].icon)}${
          bare ? "" : `<span>${esc(shown)}</span>`
        }</button>`;
    }

    _do(what, value) {
      const entity_id = this._ids.vacuum;
      if (what === "info") {
        this.dispatchEvent(
          new CustomEvent("hass-more-info", { detail: { entityId: entity_id }, bubbles: true, composed: true })
        );
      } else if (what === "fan") {
        this._hass.callService("vacuum", "set_fan_speed", { entity_id, fan_speed: value }).catch(() => {});
      } else if (what === "clean") {
        this._clean([], 1);
      } else if (what in ACTIONS) {
        this._command(what, "vacuum", ACTIONS[what].service, { entity_id });
      }
    }

    /** Cleans the chosen rooms, or everything if there are none or all. */
    _clean(chosen, passes) {
      const { rooms, did } = this._vacuum;
      const all = !chosen.length || chosen.length === rooms.length;
      if (all && (passes === 1 || !rooms.length)) {
        return this._command("clean", "vacuum", "start", { entity_id: this._ids.vacuum });
      }
      const data = { did, segments: (all ? rooms : chosen).map((room) => room.id) };
      if (passes > 1) data.repeat = passes;
      return this._command("clean", PLATFORM, "clean_rooms", data);
    }

    async _command(action, domain, service, data) {
      if (this._pending) return false;
      const pending = { action, phase: this._vacuum.phase };
      const done = () => {
        if (this._pending === pending) this._pending = undefined;
        this._render();
      };
      const waits = Boolean(ACTIONS[action].busy);
      if (waits) this._pending = pending;
      this._render();
      try {
        await this._hass.callService(domain, service, data);
      } catch {
        done(); // Home Assistant shows the reason.
        return false;
      }
      // The vacuum accepts a command a few seconds before it reports the result.
      clearTimeout(this._pendingTimer);
      if (waits) this._pendingTimer = setTimeout(done, REACTION_MS);
      return true;
    }

    _offline() {
      return `<div class="problem">${icon("mdi:cloud-off-outline")}<span><b>No connection</b>The Xiaomi Home Websocket app or the vacuum isn't answering. This card updates itself when it is back.</span></div>`;
    }
  }

  class XiaomiMapCard extends XiaomiCard {
    constructor() {
      super();
      this._chosen = new Set();
      this._passes = 1;
    }

    getCardSize() {
      return 11;
    }

    disconnectedCallback() {
      super.disconnectedCallback();
      this._subscribe(undefined);
    }

    _render() {
      super._render();
      this._subscribe(this.isConnected && this._vacuum?.connected ? this._ids?.vacuum : undefined);
    }

    /** Keeps the map of one vacuum up to date. */
    _subscribe(entityId) {
      if (entityId === this._subscribed) return;
      this._subscribed = entityId;
      this._unsubscribe?.then((stop) => stop?.()).catch(() => {});
      this._unsubscribe = undefined;
      if (!entityId) return; // keeps the last map
      if (entityId !== this._mapOf) this._map = undefined;
      this._mapOf = entityId;
      const update = (map) => {
        if (entityId !== this._subscribed) return;
        // The last map is better than none.
        if (!map.error || !this._map?.rooms) this._map = map;
        this._render();
      };
      this._unsubscribe = this._hass.connection
        .subscribeMessage(update, { type: `${PLATFORM}/subscribe_map`, entity_id: entityId })
        .catch(() => update({ error: "no_map" }));
    }

    _do(what, value) {
      if (what === "room") {
        if (!this._vacuum.ready || this._pending) return;
        const id = Number(value);
        if (!this._vacuum.rooms.some((room) => room.id === id)) return;
        if (!this._chosen.delete(id)) this._chosen.add(id);
        this._render();
      } else if (what === "passes") {
        this._passes = Number(value);
        this._render();
      } else if (what === "clean") {
        this._clean(this._chosenRooms(), this._passes).then((started) => {
          if (started) this._chosen.clear();
        });
      } else {
        super._do(what, value);
      }
    }

    _chosenRooms() {
      return this._vacuum.rooms.filter((room) => this._chosen.has(room.id));
    }

    _pill(room, on, marked, pick, style = "") {
      const content = `${marked ? icon("mdi:check") : ""}${esc(room.name)}`;
      return pick
        ? `<button type="button" class="pill${on ? " on" : ""}" style="${style}" data-do="room" data-value="${room.id}" data-focus="room-${room.id}" aria-pressed="${on}">${content}</button>`
        : `<span class="pill${on ? " on" : ""}" style="${style}">${content}</span>`;
    }

    _drawMap(vacuum) {
      const map = this._map;
      if (!map?.width) {
        const why = map ? NO_MAP[map.error] || NO_MAP.no_map : NO_MAP.loading;
        const chips = vacuum.ready
          ? vacuum.rooms.map((room) => this._pill(room, this._chosen.has(room.id), this._chosen.has(room.id), true))
          : [];
        return `<div class="sub">${why}</div>${chips.length ? `<div class="chips">${chips.join("")}</div>` : ""}`;
      }

      const { width, height, robot, charger } = map;
      const names = new Map(vacuum.rooms.map((room) => [room.id, room.name]));
      const rooms = map.rooms.map((room) => {
        const id = room.segment_id;
        const done = room.covered >= CLEANED;
        const on = vacuum.ready
          ? this._chosen.has(id)
          : done || id === map.room || Boolean(map.target?.includes(id));
        return { ...room, id, name: names.get(id) || room.name || `Room ${id}`, on, marked: vacuum.ready ? on : done };
      });
      const pick = vacuum.ready && names.size > 0; // without its rooms, it can only clean everything
      const unit = Math.max(width / 378, height / MAP_HEIGHT); // about one pixel
      const box = `viewBox="0 0 ${width} ${height}" aria-hidden="true"`;
      const size = `width: ${Math.round((MAP_HEIGHT * width) / height)}px; aspect-ratio: ${width} / ${height}`;
      return `<div class="map${pick ? " pick" : ""}" style="${size}" role="group" aria-label="Map">
        <svg ${box}>${map.floor ? `<path class="plain" d="${esc(map.floor)}"/>` : ""}${rooms
          .map((room) => `<path class="room${room.on ? " on" : ""}" fill-rule="evenodd" d="${esc(room.outline)}" data-do="room" data-value="${room.id}"/>`)
          .join("")}${vacuum.ready || !map.path ? "" : `<polyline class="track" points="${esc(map.path)}"/>`}</svg>
        ${rooms
          .map((room) => this._pill(room, room.on, room.marked, pick, `left: ${((room.label.x / width) * 100).toFixed(1)}%; top: ${((room.label.y / height) * 100).toFixed(1)}%`))
          .join("")}
        <svg class="top" ${box}>${charger ? `<circle class="charger" cx="${charger.x}" cy="${charger.y}" r="${(6 * unit).toFixed(2)}"/>` : ""}${
          robot
            ? `<circle class="robot${vacuum.phase === "error" ? " warn" : ""}" cx="${robot.x}" cy="${robot.y}" r="${(10 * unit).toFixed(2)}"/><circle class="eye" cx="${robot.x}" cy="${robot.y}" r="${(3.5 * unit).toFixed(2)}"/>`
            : ""
        }</svg></div>`;
    }

    _stats(vacuum) {
      const stats = [];
      if (vacuum.area != null) stats.push(["Cleaned", `${vacuum.area.toLocaleString(this._hass.locale?.language, { maximumFractionDigits: 1 })} m²`]);
      if (vacuum.minutes != null) stats.push(["Time", `${Math.round(vacuum.minutes)} min`]);
      const map = this._map;
      if (map?.width) {
        const { target } = map;
        const done = map.rooms.filter((room) => room.covered >= CLEANED && (!target || target.includes(room.segment_id)));
        stats.push(["Rooms done", target ? `${done.length} of ${target.length}` : done.length]);
      }
      return `<dl>${stats.map(([name, value]) => `<div><dt>${name}</dt><dd>${value}</dd></div>`).join("")}</dl>`;
    }

    _choice(what, options, current) {
      return `<div class="choice" role="group">${options
        .map(
          ([value, name]) =>
            `<button type="button" data-do="${what}" data-value="${esc(value)}" data-focus="${what}-${esc(value)}" aria-pressed="${value === current}">${esc(name)}</button>`
        )
        .join("")}</div>`;
    }

    _content(vacuum) {
      const level = vacuum.battery == null ? "" : `<span class="battery">${icon(vacuum.battery < 20 ? "mdi:battery-low" : vacuum.battery < 70 ? "mdi:battery-medium" : "mdi:battery-high")}${Math.round(vacuum.battery)}%</span>`;
      const head = `<button type="button" class="head" data-do="info" data-focus="info"><span><span class="title">${esc(this._name)}</span><span class="sub" aria-live="polite">${esc(vacuum.connected ? describe(vacuum) : "Not available")}</span></span>${vacuum.connected ? level : ""}</button>`;
      if (!vacuum.connected) return `<div class="body">${head}${this._offline()}</div>`;

      const problem = vacuum.error
        ? `<div class="problem" role="alert">${icon("mdi:alert-outline")}<span><b>${esc(vacuum.error)}</b>${esc(vacuum.hint)}</span></div>`
        : "";
      const fans =
        vacuum.phase !== "error" && vacuum.fans.length
          ? `<fieldset><legend>Suction</legend>${this._choice("fan", vacuum.fans.map((name) => [name, name]), vacuum.fan)}</fieldset>`
          : "";
      const passes =
        vacuum.ready && vacuum.rooms.length
          ? `<div class="passes"><span>Go over each room</span>${this._choice("passes", PASSES.map((name, i) => [i + 1, name]), this._passes)}</div>`
          : "";
      const actions = this._actions(vacuum).map((action, i) =>
        this._button(action, {
          label: action === "clean" ? cleanLabel(vacuum.rooms, this._chosenRooms()) : undefined,
          style: `action${i ? "" : " main"}${action === "clean" ? " wide" : ""}`,
        })
      );
      return `<div class="body">${head}${problem}${this._drawMap(vacuum)}${vacuum.ready || vacuum.error ? "" : this._stats(vacuum)}${fans}${passes}
        <div class="actions">${actions.join("")}</div></div>`;
    }
  }

  class XiaomiRoomsCard extends XiaomiCard {
    static getConfigForm() {
      const form = super.getConfigForm();
      return {
        schema: [...form.schema, { name: "due_days", default: DUE_DAYS, selector: { number: { min: 1, max: 60, mode: "box" } } }],
        computeLabel: (field) => (field.name === "due_days" ? "Days until a room is due" : form.computeLabel(field)),
      };
    }

    getCardSize() {
      return 8;
    }

    _due(room) {
      return !Number.isNaN(room.cleaned) && daysAgo(room.cleaned) >= (this._config.due_days || DUE_DAYS);
    }

    /** The rooms that are switched on: those that are due, until someone changes it. */
    _chosenRooms() {
      return this._vacuum.rooms.filter((room) => (this._chosen ? this._chosen.has(room.id) : this._due(room)));
    }

    _do(what, value) {
      if (what === "room") {
        this._chosen ??= new Set(this._chosenRooms().map((room) => room.id));
        const id = Number(value);
        if (!this._chosen.delete(id)) this._chosen.add(id);
        this._render();
      } else if (what === "clean") {
        this._clean(this._chosenRooms(), 1).then((started) => {
          if (started) this._chosen = undefined;
        });
      } else {
        super._do(what, value);
      }
    }

    _when(room) {
      if (Number.isNaN(room.cleaned)) return "Not recorded yet";
      const days = daysAgo(room.cleaned);
      if (days > 1) return `${days} days ago`;
      if (days === 1) return "Yesterday";
      const { language, time_format: format } = this._hass.locale || {};
      const time = new Date(room.cleaned).toLocaleTimeString(language, {
        hour: "numeric",
        minute: "2-digit",
        hour12: { 12: true, 24: false }[format],
      });
      return `Today, ${time}`;
    }

    _content(vacuum) {
      const head = `<div><span class="title">${esc(this._config.name || "Rooms")}</span><span class="sub">Longest without a clean first</span></div>`;
      if (!vacuum.connected) return `<div class="body">${head}${this._offline()}</div>`;
      if (!vacuum.rooms.length) {
        return `<div class="body">${head}<div>The vacuum hasn't reported its rooms. It can do that while it is docked, if it has a saved map with rooms.</div></div>`;
      }
      const chosen = this._chosenRooms();
      const ids = new Set(chosen.map((room) => room.id));
      const rows = [...vacuum.rooms]
        .sort((a, b) => (a.cleaned || 0) - (b.cleaned || 0) || a.name.localeCompare(b.name))
        .map(
          (room) => `<label><span>${esc(room.name)}<span class="sub${this._due(room) ? " due" : ""}">${this._when(room)}</span></span>
          <input type="checkbox" role="switch" data-do="room" data-value="${room.id}" data-focus="room-${room.id}" ${ids.has(room.id) ? "checked" : ""}></label>`
        );
      const pending = this._pending?.action === "clean";
      const label = pending
        ? ACTIONS.clean.busy
        : vacuum.ready
          ? chosen.length
            ? cleanLabel(vacuum.rooms, chosen)
            : "Choose a room"
          : describe(vacuum);
      return `<div class="body">${head}<div class="rows">${rows.join("")}</div>
        <button type="button" class="full" data-do="clean" data-focus="clean" aria-live="polite" ${pending ? 'aria-busy="true"' : ""} ${vacuum.ready && chosen.length && !this._pending ? "" : "disabled"}>${esc(label)}</button></div>`;
    }
  }

  class XiaomiCompactCard extends XiaomiCard {
    getCardSize() {
      return 2;
    }

    _content(vacuum) {
      const warn = !vacuum.connected || vacuum.error;
      let text = vacuum.connected ? vacuum.error || describe(vacuum) : "No connection";
      if (!warn && vacuum.phase === "docked") text = vacuum.battery == null ? "Docked" : `Docked, ${Math.round(vacuum.battery)}% battery`;
      if (!warn && vacuum.phase === "cleaning") {
        text = vacuum.room ? `Cleaning ${vacuum.room}` : "Cleaning";
        if (vacuum.minutes != null) text += `, ${Math.round(vacuum.minutes)} min`;
      }
      if (this._pending) text = ACTIONS[this._pending.action].busy;
      const tone = warn ? " warn" : "";
      const symbol = !vacuum.connected ? "mdi:cloud-off-outline" : vacuum.error ? "mdi:alert-outline" : "mdi:robot-vacuum";
      // Two at most: with a problem, finding the robot matters more than the dock.
      const actions = this._actions(vacuum).filter((action) => action !== (vacuum.phase === "error" ? "dock" : "find"));
      return `<div class="compact"><button type="button" class="info" data-do="info" data-focus="info"><span class="badge${tone}">${icon(symbol)}</span>
          <span style="min-width: 0"><b>${esc(this._name)}</b><span class="sub${tone}" aria-live="polite">${esc(text)}</span></span></button>
        ${actions.map((action) => this._button(action, { style: "square", bare: true })).join("")}</div>`;
    }
  }

  const CARDS = [
    ["xiaomi-map-card", XiaomiMapCard, "Xiaomi vacuum map", "Choose rooms on the map, start your vacuum, and watch it clean"],
    ["xiaomi-rooms-card", XiaomiRoomsCard, "Xiaomi vacuum rooms", "When each room was last cleaned, with a switch to clean it"],
    ["xiaomi-compact-card", XiaomiCompactCard, "Xiaomi vacuum compact", "The state of your vacuum in one row, with the buttons for right now"],
  ];
  window.customCards = window.customCards || [];
  for (const [type, card, name, description] of CARDS) {
    if (customElements.get(type)) continue;
    customElements.define(type, card);
    window.customCards.push({
      type,
      name,
      description,
      preview: true,
      documentationURL: "https://github.com/alex-savin/hassio-integration-xiaomi#dashboard-cards",
    });
  }
}
