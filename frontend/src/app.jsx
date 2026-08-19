import { useState, useEffect, useRef, useCallback, useMemo } from "react";
import AuthScreen from "./AuthScreen";
import * as UI from "./ui";
import { Button, IconButton, Card, Tabs, Badge, Spinner, Progress,
         Option, Stack, Row, SectionLabel, EmptyState,
         SPACE, RADIUS, TYPE, FONT, EASE, DUR } from "./ui";

const API = "";

(() => {
  if (document.getElementById("sai-fonts")) return;
  const l = document.createElement("link");
  l.id = "sai-fonts"; l.rel = "stylesheet";
  l.href = "https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;600;700;800&family=DM+Sans:wght@400;500;600;700&family=Fira+Code:wght@400;500;600&display=swap";
  document.head.appendChild(l);
})();

// ── Themes ─────────────────────────────────────────────────────────────────────
// The palette now lives in ui.jsx. This adapter keeps the old token names the
// screens already reference (t.acc, t.border, t.elevated ...) pointing at the
// new scale, so the restyle lands everywhere at once instead of needing 1,100
// lines of find-and-replace.
//
// success/danger/gold used to be three names for the same pure white, which is
// why a right and a wrong quiz answer looked identical. State is now carried by
// the <Option> component's form vocabulary, not by these colours.
const adapt = (u) => ({
  bg: u.bg, surface: u.surface, elevated: u.elevated, overlay: u.overlay,
  sunken: u.sunken,
  border: u.line, borderHov: u.lineStrong, borderAcc: u.lineLoud,
  text: u.text, muted: u.muted, faint: u.faint,
  acc: u.accent, accLt: u.text, accDk: u.muted,
  accDim: u.wash, accGlow: u.ring,
  sec: u.muted, secDim: u.wash,
  success: u.accent, successDim: u.wash,
  danger: u.accent, dangerDim: u.wash,
  gold: u.accent, goldDim: u.wash,
  onAcc: u.onAccent,
  shadow: u.shadowLg, shadowSm: u.shadow,
  particleCol: u.name === "dark" ? "rgba(255,255,255," : "rgba(0,0,0,",
  particleCol2: u.name === "dark" ? "rgba(170,170,180," : "rgba(110,110,120,",
  sidebarBg: u.name === "dark" ? "rgba(8,8,10,.82)" : "rgba(255,255,255,.82)",
});
const THEMES = { dark: adapt(UI.THEME.dark), light: adapt(UI.THEME.light) };

const injectCSS = UI.injectCSS;

// ── Icons ──────────────────────────────────────────────────────────────────────
const P = {
  book: "M4 19.5A2.5 2.5 0 016.5 17H20M6.5 2H20v20H6.5A2.5 2.5 0 014 19.5v-15A2.5 2.5 0 016.5 2z",
  upload: "M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4M17 8l-5-5-5 5M12 3v12",
  file: "M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8zM14 2v6h6",
  card: "M2 5h20v14H2zM2 10h20",
  quiz: "M9.09 9a3 3 0 015.83 1c0 2-3 3-3 3M12 17h.01",
  map: "M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3V6zM9 3v15M15 6v15",
  chat: "M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z",
  settings: "M12 15a3 3 0 100-6 3 3 0 000 6zM19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 010 2.83 2 2 0 01-2.83 0l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-4 0v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83-2.83l.06-.06A1.65 1.65 0 004.68 15a1.65 1.65 0 00-1.51-1H3a2 2 0 010-4h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 012.83-2.83l.06.06A1.65 1.65 0 009 4.68a1.65 1.65 0 001-1.51V3a2 2 0 014 0v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 012.83 2.83l-.06.06A1.65 1.65 0 0019.4 9a1.65 1.65 0 001.51 1H21a2 2 0 010 4h-.09a1.65 1.65 0 00-1.51 1z",
  logout: "M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4M16 17l5-5-5-5M21 12H9",
  plus: "M12 5v14M5 12h14",
  x: "M18 6L6 18M6 6l12 12",
  check: "M20 6L9 17l-5-5",
  send: "M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z",
  download: "M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4M7 10l5 5 5-5M12 15V3",
  trophy: "M6 9H4.5a2.5 2.5 0 010-5H6M18 9h1.5a2.5 2.5 0 000-5H18M4 22h16M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22M18 2H6v7a6 6 0 006 6 6 6 0 006-6V2z",
  menu: "M3 12h18M3 6h18M3 18h18",
  arrow: "M5 12h14M12 5l7 7-7 7",
  sun: "M12 7a5 5 0 100 10A5 5 0 0012 7zM12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42",
  moon: "M21 12.79A9 9 0 1111.21 3 7 7 0 0021 12.79z",
  trash: "M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6",
  zap: "M13 2L3 14h9l-1 8 10-12h-9l1-8z",
  sparkle: "M12 3l1.68 5.17H19l-4.58 3.33 1.75 5.38L12 14.17l-4.17 2.71 1.75-5.38L5 8.17h5.32z",
  timer: "M12 22c5.523 0 10-4.477 10-10S17.523 2 12 2 2 6.477 2 12s4.477 10 10 10zM12 6v6l4 2",
  play: "M5 3l14 9-14 9V3z",
  pause: "M6 4h4v16H6zM14 4h4v16h-4z",
  reset: "M1 4v6h6M23 20v-6h-6M20.49 9A9 9 0 005.64 5.64L1 10M23 14l-4.64 4.36A9 9 0 013.51 15",
  coffee: "M18 8h1a4 4 0 010 8h-1M2 8h16v9a4 4 0 01-4 4H6a4 4 0 01-4-4V8zM6 1v3M10 1v3M14 1v3",
  brand: "M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z M12 0 Q12 4 8 4 Q12 4 12 8 Q12 4 16 4 Q12 4 12 0 Z",
};
const Ic = ({ n, size = 16, color = "currentColor", style: s }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" style={s}>
    <path d={P[n]} />
  </svg>
);


// Login removed as per simplified no-auth flow

// ── Settings ───────────────────────────────────────────────────────────────────
// ── Shared Components ──────────────────────────────────────────────────────────
const DragSlider = ({ label, val, min, max, onChange, fmt, color, theme, smooth = true }) => {
  const t = THEMES[theme];
  const [localVal, setLocalVal] = useState(val);
  const isDragging = useRef(false);

  useEffect(() => {
    if (!isDragging.current) setLocalVal(val);
  }, [val]);

  const fillPct = ((localVal - min) / (max - min)) * 100;

  return (
    <div style={{ marginBottom: 22 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
        <span style={{ fontSize: 13, color: t.muted }}>{label}</span>
        <span style={{ fontFamily: "'Fira Code',monospace", fontSize: 11, color: color || t.acc, background: t.elevated, padding: "3px 10px", borderRadius: 6, border: `1px solid ${t.border}`, minWidth: 60, textAlign: "center" }}>{fmt ? fmt(Math.round(localVal)) : Math.round(localVal)}</span>
      </div>
      <div style={{ position: "relative", height: 24, display: "flex", alignItems: "center" }}>
        {/* Track Container (Clipped) */}
        <div style={{ position: "absolute", inset: "9px 0", background: t.elevated, borderRadius: 3, overflow: "hidden", pointerEvents: "none" }}>
          <div style={{ position: "absolute", left: 0, top: 0, height: "100%", width: `${fillPct}%`, background: color || t.acc, transition: isDragging.current ? "none" : "width .2s cubic-bezier(.16,1,.3,1)" }} />
        </div>
        {/* Interaction Layer */}
        <input type="range" min={min} max={max} value={localVal} step={smooth ? 0.01 : 1} 
          onMouseDown={() => isDragging.current = true}
          onMouseUp={() => { isDragging.current = false; setLocalVal(val); }}
          onTouchStart={() => isDragging.current = true}
          onTouchEnd={() => { isDragging.current = false; setLocalVal(val); }}
          onChange={e => {
            const v = Number(e.target.value);
            setLocalVal(v);
            const rounded = Math.round(v);
            if (rounded !== val) onChange(rounded);
          }}
          style={{ position: "absolute", inset: 0, width: "100%", height: "100%", background: "transparent", zIndex: 2 }} />
      </div>
    </div>
  );
};

// ── Settings ───────────────────────────────────────────────────────────────────
function Settings({ onClose, theme, setTheme, user, setUser, prefs, setPrefs }) {
  const t = THEMES[theme]; const [tab, setTab] = useState("appearance");


  return (
    <div onClick={onClose} style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,.75)", zIndex: 500, display: "flex", alignItems: "center", justifyContent: "center", backdropFilter: "blur(14px)" }}>
      <div onClick={e => e.stopPropagation()} className="fu" style={{ width: 560, maxHeight: "80vh", background: t.surface, border: `1px solid ${t.border}`, borderRadius: 22, overflow: "hidden", boxShadow: t.shadow }}>
        <div style={{ padding: "20px 26px", borderBottom: `1px solid ${t.border}`, display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <span style={{ fontFamily: "'Outfit',sans-serif", fontSize: 22, fontWeight: 600 }}>Settings</span>
          <button onClick={onClose} style={{ background: "none", border: "none", color: t.muted, cursor: "pointer", display: "flex", padding: 4 }}><Ic n="x" size={16} /></button>
        </div>
        <div style={{ display: "flex", height: "calc(80vh - 65px)" }}>
          <div style={{ width: 155, borderRight: `1px solid ${t.border}`, padding: "12px 8px", display: "flex", flexDirection: "column", gap: 2 }}>
            {[["appearance", "Appearance"], ["study", "Study Defaults"], ["account", "Account"]].map(([id, lbl]) => (
              <button key={id} onClick={() => setTab(id)} style={{ padding: "9px 14px", borderRadius: 9, border: "none", cursor: "pointer", fontSize: 13, fontWeight: 500, textAlign: "left", background: tab === id ? t.accDim : "transparent", color: tab === id ? t.acc : t.muted, transition: "all .15s" }}>{lbl}</button>
            ))}
          </div>
          <div style={{ flex: 1, padding: "24px", overflowY: "auto" }}>
            {tab === "appearance" && (
              <div>
                <p style={{ fontSize: 10, letterSpacing: ".1em", textTransform: "uppercase", color: t.faint, fontFamily: "'Fira Code',monospace", marginBottom: 16 }}>Color Theme</p>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                  {["dark", "light"].map(th => {
                    const tt = THEMES[th]; return (
                      <div key={th} onClick={() => setTheme(th)} style={{ padding: "18px 16px", borderRadius: 14, cursor: "pointer", border: `2px solid ${theme === th ? tt.acc : tt.border}`, background: th === "dark" ? tt.bg : tt.bg, transition: "all .2s", position: "relative", overflow: "hidden" }}>
                        <Ic n={th === "dark" ? "moon" : "sun"} size={18} color={tt.acc} />
                        <div style={{ marginTop: 10, fontSize: 13, fontWeight: 600, color: tt.text }}>{th === "dark" ? "Night Mode" : "Day Mode"}</div>
                        {theme === th && <div style={{ marginTop: 8, fontSize: 10, color: tt.acc, fontFamily: "'Fira Code',monospace" }}>✓ Active</div>}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
            {tab === "study" && (
              <div>
                <p style={{ fontSize: 10, letterSpacing: ".1em", textTransform: "uppercase", color: t.faint, fontFamily: "'Fira Code',monospace", marginBottom: 20 }}>Output Preferences</p>
                <DragSlider label="Note detail level" val={prefs.noteDetail} min={1} max={3} onChange={v => setPrefs(p => ({ ...p, noteDetail: v }))} fmt={v => ["", "Brief", "Standard", "In-depth"][v]} theme={theme} smooth={false} />
                <DragSlider label="Flashcard count" val={prefs.flashcardCount} min={5} max={40} onChange={v => setPrefs(p => ({ ...p, flashcardCount: v }))} theme={theme} />
                <DragSlider label="Quiz questions" val={prefs.quizCount} min={5} max={20} onChange={v => setPrefs(p => ({ ...p, quizCount: v }))} theme={theme} />
              </div>
            )}
            {tab === "account" && (
              <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                <div style={{ padding: "20px", background: t.elevated, borderRadius: 14 }}>
                  <div style={{ width: 48, height: 48, borderRadius: "50%", background: t.accDim, border: `1px solid ${t.borderAcc}`, display: "flex", alignItems: "center", justifyContent: "center", fontFamily: "'Outfit',sans-serif", fontSize: 22, color: t.acc, marginBottom: 12 }}>{user.name?.charAt(0).toUpperCase()}</div>
                  <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <label style={{ fontSize: 10, color: t.faint, fontFamily: "'Fira Code',monospace", textTransform: "uppercase" }}>User Name</label>
                    <input 
                      value={user.name} 
                      onChange={e => setUser(u => ({ ...u, name: e.target.value }))}
                      style={{ background: "transparent", border: "none", borderBottom: `1px solid ${t.border}`, color: t.text, fontFamily: "'Outfit',sans-serif", fontSize: 20, fontWeight: 600, outline: "none", padding: "4px 0" }}
                    />
                  </div>
                </div>
                <div style={{ padding: "18px 20px", background: t.goldDim, borderRadius: 14, border: `1px solid ${t.gold}33`, display: "flex", alignItems: "center", gap: 16 }}>
                  <Ic n="trophy" size={22} color={t.gold} />
                  <div>
                    <div style={{ fontSize: 11, color: t.muted, marginBottom: 2 }}>Lifetime Study Points</div>
                    <div style={{ fontFamily: "'Outfit',sans-serif", fontSize: 38, fontWeight: 700, color: t.gold, lineHeight: 1 }}>{user.score} <span style={{ fontSize: 14, fontFamily: "'DM Sans',sans-serif", fontWeight: 400 }}>pts</span></div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

// ── Upload ─────────────────────────────────────────────────────────────────────
function Upload({ theme, onGenerate, prefs, setPrefs }) {
  const t = THEMES[theme];
  const [drag, setDrag] = useState(false);
  const [files, setFiles] = useState([]);
  const [mode, setMode] = useState("notes");
  const fileRef = useRef();
  const addFiles = fs => setFiles(p => [...p, ...Array.from(fs).filter(f => f.name.endsWith(".pdf"))]);
  const modes = [
    { id: "notes", icon: "file", label: "Structured Notes", desc: "Sections, key terms & takeaways" },
    { id: "flashcards", icon: "card", label: "Flashcards", desc: `${prefs.flashcardCount} cards for active recall` },
    { id: "quiz", icon: "quiz", label: "Quiz", desc: `${prefs.quizCount} MCQ questions` },
    { id: "mindmap", icon: "map", label: "Mind Map", desc: "Visual concept hierarchy" },
    { id: "glossary", icon: "book", label: "Glossary", desc: "Key terms and definitions" },
    { id: "revision", icon: "zap", label: "Revision Notes", desc: "Condensed bullet points" },
    { id: "exam", icon: "sparkle", label: "Exam Questions", desc: "Advanced application questions" },
  ];

  return (
    <div style={{ maxWidth: 860, margin: "0 auto", padding: `${SPACE["5xl"]}px 5vw` }}>
      <Stack gap={SPACE.lg} className="fu" style={{ marginBottom: SPACE["5xl"] }}>
        <Badge theme={theme} tone="outline" style={{ alignSelf: "flex-start" }}>
          <Ic n="sparkle" size={11} /> AI-powered study assistant
        </Badge>
        <h1 style={{ ...TYPE.h1 }}>
          Turn any PDF into<br />structured knowledge.
        </h1>
        <p style={{ ...TYPE.bodyLg, color: t.muted, maxWidth: 460 }}>
          Upload lecture notes, textbooks or research papers. Get study material
          tailored to how you learn.
        </p>
      </Stack>

      <div className="fu d1"
        onDragOver={e => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={e => { e.preventDefault(); setDrag(false); addFiles(e.dataTransfer.files); }}
        onClick={() => fileRef.current.click()}
        style={{ border: `1px dashed ${drag ? t.borderAcc : t.borderHov}`,
                 borderRadius: RADIUS.lg, padding: `${SPACE["4xl"]}px ${SPACE["2xl"]}px`,
                 textAlign: "center", cursor: "pointer", marginBottom: SPACE.md,
                 background: drag ? t.accDim : t.surface,
                 transition: `background ${DUR.base} ${EASE}, border-color ${DUR.base} ${EASE}` }}>
        <input ref={fileRef} type="file" accept=".pdf" multiple
               onChange={e => addFiles(e.target.files)} style={{ display: "none" }} />
        <div style={{ width: 44, height: 44, borderRadius: RADIUS.md,
                      background: t.accDim, border: `1px solid ${t.border}`,
                      display: "flex", alignItems: "center", justifyContent: "center",
                      margin: `0 auto ${SPACE.md}px` }}>
          <Ic n="upload" size={19} color={t.acc} />
        </div>
        <div style={{ ...TYPE.title, marginBottom: SPACE.xs }}>Drop PDF files here</div>
        <div style={{ ...TYPE.caption, color: t.faint }}>
          or click to browse · multiple files supported · max 25 MB each
        </div>
      </div>

      {files.length > 0 && (
        <Stack gap={SPACE.sm} className="fi" style={{ marginBottom: SPACE.xl }}>
          {files.map((f, i) => (
            <Row key={i} style={{ padding: `${SPACE.md}px ${SPACE.lg}px`,
                                  background: t.surface, border: `1px solid ${t.border}`,
                                  borderRadius: RADIUS.md }}>
              <Ic n="file" size={14} color={t.muted} />
              <span style={{ flex: 1, ...TYPE.body, overflow: "hidden",
                             textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{f.name}</span>
              <span style={{ ...TYPE.meta, color: t.faint }}>
                {(f.size / 1024 / 1024).toFixed(1)} MB
              </span>
              <IconButton theme={theme} label={`Remove ${f.name}`} size={26}
                onClick={e => { e.stopPropagation(); setFiles(p => p.filter((_, j) => j !== i)); }}>
                <Ic n="x" size={13} />
              </IconButton>
            </Row>
          ))}
        </Stack>
      )}

      <SectionLabel theme={theme} style={{ marginBottom: SPACE.md }}>Study format</SectionLabel>
      <div className="fu d2" style={{ display: "grid",
             gridTemplateColumns: "repeat(auto-fit,minmax(220px,1fr))",
             gap: SPACE.sm, marginBottom: SPACE.xl }}>
        {modes.map(m => {
          const active = mode === m.id;
          return (
            <Card key={m.id} theme={theme} interactive selected={active}
                  padding={SPACE.lg} onClick={() => setMode(m.id)}>
              <Row justify="space-between" style={{ marginBottom: SPACE.sm }}>
                <Ic n={m.icon} size={16} color={active ? t.acc : t.muted} />
                {active && <Ic n="check" size={13} color={t.acc} />}
              </Row>
              <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 2 }}>{m.label}</div>
              <div style={{ ...TYPE.caption, color: t.faint }}>{m.desc}</div>
            </Card>
          );
        })}
      </div>

      <Card theme={theme} className="fu d3" padding={SPACE.lg}
            style={{ marginBottom: SPACE.xl }}>
        <DragSlider label="Detail level" val={prefs.noteDetail} min={1} max={3}
          onChange={v => setPrefs(p => ({ ...p, noteDetail: v }))}
          fmt={v => ["", "Brief", "Standard", "In-depth"][v]} theme={theme} smooth={false} />
        <Row justify="space-between" style={{ ...TYPE.meta, color: t.faint, marginTop: -6 }}>
          <span>Brief</span><span>Standard</span><span>In-depth</span>
        </Row>
      </Card>

      <Button theme={theme} variant="solid" size="lg" full className="fu d4"
              disabled={!files.length} onClick={() => files.length && onGenerate(files, mode)}
              icon={<Ic n="sparkle" size={16} />}>
        Generate {files.length > 1 ? `from ${files.length} PDFs` : "study material"}
      </Button>
    </div>
  );
}

// ── Loading ────────────────────────────────────────────────────────────────────
function Loading({ theme, fileCount }) {
  const t = THEMES[theme];
  const [step, setStep] = useState(0);
  const steps = ["Reading document structure", "Extracting key concepts",
                 "Building study material", "Formatting output"];
  useEffect(() => {
    const iv = setInterval(() => setStep(s => Math.min(s + 1, steps.length - 1)), 4500);
    return () => clearInterval(iv);
  }, [steps.length]);

  return (
    <Stack gap={SPACE["2xl"]}
      style={{ alignItems: "center", justifyContent: "center", height: "100%",
               padding: SPACE["4xl"] }}>
      <Spinner theme={theme} size={26} />
      <Stack gap={SPACE.xs} style={{ alignItems: "center" }}>
        <h2 style={{ ...TYPE.h3 }}>
          Processing {fileCount > 1 ? `${fileCount} documents` : "your document"}
        </h2>
        <p style={{ ...TYPE.caption, color: t.muted }}>Usually 15–30 seconds</p>
      </Stack>

      <Stack gap={SPACE.md} style={{ width: "100%", maxWidth: 320 }}>
        {steps.map((label, i) => (
          <Row key={i} gap={SPACE.md}
               style={{ opacity: i <= step ? 1 : .3,
                        transition: `opacity ${DUR.slow} ${EASE}` }}>
            <div style={{ width: 18, height: 18, borderRadius: "50%", flexShrink: 0,
                          border: `1px solid ${i <= step ? t.acc : t.border}`,
                          background: i < step ? t.acc : "transparent",
                          display: "flex", alignItems: "center",
                          justifyContent: "center",
                          transition: `all ${DUR.slow} ${EASE}` }}>
              {i < step
                ? <Ic n="check" size={10} color={t.onAcc} />
                : i === step
                  ? <div style={{ width: 5, height: 5, borderRadius: "50%",
                                  background: t.acc,
                                  animation: "pulse 1.2s ease-in-out infinite" }} />
                  : null}
            </div>
            <span style={{ ...TYPE.body,
                           color: i === step ? t.text : t.muted,
                           fontWeight: i === step ? 500 : 400 }}>{label}</span>
          </Row>
        ))}
      </Stack>

      <Progress theme={theme} value={((step + 1) / steps.length) * 100}
                style={{ width: "100%", maxWidth: 320 }} />
    </Stack>
  );
}

// ── Notes ──────────────────────────────────────────────────────────────────────
function Notes({ data, theme, onExplain }) {
  const t = THEMES[theme]; const [open, setOpen] = useState(new Set([0]));
  const toggle = i => setOpen(s => { const n = new Set(s); n.has(i) ? n.delete(i) : n.add(i); return n; });

  const handleMouseUp = useCallback(() => {
    const selection = window.getSelection();
    if (!selection) return;
    const text = selection.toString().trim();
    if (text && text.length > 5 && text.length < 600) {
      onExplain(text);
    }
  }, [onExplain]);

  return (
    <div onMouseUp={handleMouseUp}>
      <div style={{ padding: "10px 14px", background: t.accDim, border: `1px solid ${t.borderAcc}`, borderRadius: 10, fontSize: 12, color: t.acc, marginBottom: 20, display: "flex", gap: 8, alignItems: "center" }}>
        <Ic n="zap" size={12} color={t.acc} /> Select any text to get an instant AI explanation
      </div>
      {data.sections?.map((s, i) => (
        <div key={i} className="fu" style={{ animationDelay: `${i * .04}s`, background: t.surface, border: `1px solid ${t.border}`, borderRadius: 14, marginBottom: 8, overflow: "hidden" }}>
          <div onClick={() => toggle(i)} style={{ padding: "15px 20px", display: "flex", alignItems: "center", justifyContent: "space-between", cursor: "pointer", transition: "background .15s" }}
            onMouseEnter={e => e.currentTarget.style.background = t.elevated} onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <span style={{ fontFamily: "'Fira Code',monospace", fontSize: 10, color: t.acc, background: t.accDim, padding: "2px 7px", borderRadius: 4 }}>{String(i + 1).padStart(2, "0")}</span>
              <span style={{ fontFamily: "'Outfit',sans-serif", fontSize: 16, fontWeight: 500 }}>{s.heading}</span>
            </div>
            <div style={{ transform: open.has(i) ? "rotate(180deg)" : "rotate(0)", transition: "transform .25s", color: t.faint }}>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"><polyline points="6,9 12,15 18,9" /></svg>
            </div>
          </div>
          {open.has(i) && (
            <div className="fi" style={{ padding: "0 20px 20px", borderTop: `1px solid ${t.border}` }}>
              <p style={{ fontSize: 14, lineHeight: 1.9, color: t.muted, marginTop: 16 }}>{s.content}</p>
              {s.key_terms?.length > 0 && (
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 14 }}>
                  {s.key_terms.map((term, j) => (
                    <span key={j} onClick={e => { e.stopPropagation(); onExplain(term); }} style={{ padding: "4px 10px", background: t.elevated, border: `1px solid ${t.border}`, borderRadius: 20, fontSize: 11, fontFamily: "'Fira Code',monospace", color: t.muted, cursor: "pointer", transition: "all .15s" }}
                      onMouseEnter={e => { e.target.style.borderColor = t.acc; e.target.style.color = t.acc; e.target.style.background = t.accDim; }}
                      onMouseLeave={e => { e.target.style.borderColor = t.border; e.target.style.color = t.muted; e.target.style.background = t.elevated; }}>
                      {term}
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      ))}
      {data.key_takeaways?.length > 0 && (
        <div style={{ background: t.surface, border: `1px solid ${t.borderAcc}`, borderRadius: 14, padding: "20px", marginTop: 8 }}>
          <div style={{ fontSize: 10, letterSpacing: ".1em", textTransform: "uppercase", color: t.acc, fontFamily: "'Fira Code',monospace", marginBottom: 16 }}>Key Takeaways</div>
          {data.key_takeaways.map((tk, i) => (
            <div key={i} style={{ display: "flex", gap: 14, marginBottom: i < data.key_takeaways.length - 1 ? 14 : 0 }}>
              <div style={{ width: 2, background: t.acc, borderRadius: 1, flexShrink: 0, minHeight: 20 }} />
              <p style={{ fontSize: 14, color: t.muted, lineHeight: 1.8 }}>{tk}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Flashcards ─────────────────────────────────────────────────────────────────
function Flashcards({ data, theme }) {
  const t = THEMES[theme]; const [flipped, setFlipped] = useState(new Set());
  const cards = data.flashcards || [];
  const toggle = i => setFlipped(s => { const n = new Set(s); n.has(i) ? n.delete(i) : n.add(i); return n; });
  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", gap: 14, marginBottom: 20 }}>
        <div style={{ flex: 1, height: 2, background: t.elevated, borderRadius: 1 }}>
          <div style={{ height: "100%", width: `${(flipped.size / cards.length) * 100}%`, background: t.acc, borderRadius: 1, transition: "width .5s cubic-bezier(.16,1,.3,1)" }} />
        </div>
        <span style={{ fontFamily: "'Fira Code',monospace", fontSize: 11, color: t.muted }}>{flipped.size}/{cards.length} revealed</span>
      </div>
      <div style={{ padding: "8px 12px", background: t.successDim, border: `1px solid ${t.success}33`, borderRadius: 8, fontSize: 12, color: t.success, marginBottom: 18 }}>Click any card to reveal the answer</div>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
        {cards.map((fc, i) => {
          const isFlipped = flipped.has(i);
          const dc = { easy: t.success, medium: t.gold, hard: t.danger }[fc.difficulty] || t.acc;
          return (
            <div key={i} className="fu" style={{ animationDelay: `${i * .03}s`, height: 178, perspective: 900, cursor: "pointer" }} onClick={() => toggle(i)}>
              <div style={{ position: "relative", width: "100%", height: "100%", transformStyle: "preserve-3d", transition: "transform .55s cubic-bezier(.16,1,.3,1)", transform: isFlipped ? "rotateY(180deg)" : "rotateY(0)" }}>
                <div style={{ position: "absolute", inset: 0, backfaceVisibility: "hidden", background: t.surface, border: `1px solid ${t.border}`, borderRadius: 14, padding: "18px 16px", display: "flex", flexDirection: "column", justifyContent: "center", alignItems: "center", textAlign: "center" }}>
                  <span style={{ fontSize: 9, letterSpacing: ".1em", textTransform: "uppercase", color: t.faint, fontFamily: "'Fira Code',monospace", marginBottom: 10 }}>Question</span>
                  <p style={{ fontSize: 13, lineHeight: 1.65, color: t.text }}>{fc.front}</p>
                  <span style={{ position: "absolute", top: 10, right: 10, padding: "1px 7px", borderRadius: 4, fontSize: 9, fontFamily: "'Fira Code',monospace", background: dc + "22", color: dc }}>{fc.difficulty}</span>
                </div>
                <div style={{ position: "absolute", inset: 0, backfaceVisibility: "hidden", transform: "rotateY(180deg)", background: t.accDim, border: `1px solid ${t.borderAcc}`, borderRadius: 14, padding: "18px 16px", display: "flex", flexDirection: "column", justifyContent: "center", alignItems: "center", textAlign: "center" }}>
                  <span style={{ fontSize: 9, letterSpacing: ".1em", textTransform: "uppercase", color: t.acc, fontFamily: "'Fira Code',monospace", marginBottom: 10 }}>Answer</span>
                  <p style={{ fontSize: 13, lineHeight: 1.65, color: t.acc }}>{fc.back}</p>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

// ── Quiz ───────────────────────────────────────────────────────────────────────
function Quiz({ data, theme, onScore }) {
  const t = THEMES[theme];
  const [answers, setAnswers] = useState({});
  const questions = data.questions || [];
  const score = Object.entries(answers).filter(([qi, a]) => a === questions[qi]?.answer).length;
  const done = Object.keys(answers).length === questions.length && questions.length > 0;
  const pct = questions.length ? (score / questions.length) * 100 : 0;

  const answer = (qi, key) => {
    if (answers[qi]) return;
    const next = { ...answers, [qi]: key };
    setAnswers(next);
    if (Object.keys(next).length === questions.length) {
      const final = Object.entries(next).filter(([i, a]) => a === questions[i]?.answer).length;
      onScore?.(final * 10);
    }
  };

  return (
    <Stack gap={SPACE.md}>
      {done && (
        <Card theme={theme} className="fu" padding={SPACE["3xl"]}
              style={{ textAlign: "center" }}>
          <div style={{ ...TYPE.h1, fontSize: 52, marginBottom: SPACE.xs }}>
            {score}<span style={{ ...TYPE.h3, color: t.faint }}>/{questions.length}</span>
          </div>
          <Progress theme={theme} value={pct}
                    style={{ maxWidth: 220, margin: `${SPACE.md}px auto` }} />
          <p style={{ ...TYPE.body, color: t.muted, marginBottom: SPACE.lg }}>
            {pct > 80 ? "Outstanding performance."
              : pct > 50 ? "Good effort — review the missed ones."
              : "Keep studying and try again."}
          </p>
          <Button theme={theme} variant="outline"
                  icon={<Ic n="reset" size={14} />}
                  onClick={() => setAnswers({})}>Retry quiz</Button>
        </Card>
      )}

      {questions.map((q, qi) => {
        const chosen = answers[qi];
        return (
          <Card key={qi} theme={theme} className="fu"
                style={{ animationDelay: `${qi * 0.04}s` }}>
            <Row justify="space-between" style={{ marginBottom: SPACE.md }}>
              <SectionLabel theme={theme}>
                Question {String(qi + 1).padStart(2, "0")} of {String(questions.length).padStart(2, "0")}
              </SectionLabel>
              {chosen && (
                <Badge theme={theme} tone={chosen === q.answer ? "solid" : "outline"}>
                  <Ic n={chosen === q.answer ? "check" : "x"} size={11} />
                  {chosen === q.answer ? "Correct" : "Incorrect"}
                </Badge>
              )}
            </Row>

            <p style={{ ...TYPE.title, lineHeight: 1.5, marginBottom: SPACE.lg }}>
              {q.question}
            </p>

            <Stack gap={SPACE.sm}>
              {(q.options || []).map((opt, oi) => {
                const key = opt.charAt(0);
                const isChosen = chosen === key;
                const isCorrect = key === q.answer;
                // Form, not hue: filled = right, dashed + struck = the wrong
                // one you picked, dimmed outline = the rest.
                const state = !chosen ? "idle"
                  : isCorrect ? "correct"
                  : isChosen ? "wrong" : "idle";
                return (
                  <Option
                    key={oi} theme={theme} state={state}
                    onClick={() => answer(qi, key)}
                    label={opt.substring(3)}
                    prefix={
                      <span style={{ ...TYPE.meta, fontSize: 10,
                                     border: `1px solid currentColor`, opacity: .55,
                                     borderRadius: RADIUS.sm, padding: "1px 6px",
                                     flexShrink: 0 }}>{key}</span>
                    }
                    suffix={chosen && (isCorrect
                      ? <Ic n="check" size={14} />
                      : isChosen ? <Ic n="x" size={14} /> : null)}
                  />
                );
              })}
            </Stack>

            {chosen && q.explanation && (
              <div className="fi" style={{ marginTop: SPACE.md, padding: SPACE.md,
                     background: t.sunken, borderRadius: RADIUS.md,
                     borderLeft: `2px solid ${t.borderAcc}`,
                     ...TYPE.caption, color: t.muted }}>
                {q.explanation}
              </div>
            )}
          </Card>
        );
      })}
    </Stack>
  );
}

// ── Mind Map ───────────────────────────────────────────────────────────────────
function MindMap({ data, theme }) {
  const t = THEMES[theme]; const ref = useRef();
  useEffect(() => {
    const canvas = ref.current; if (!canvas || !data.branches) return;
    const ctx = canvas.getContext("2d");
    const W = canvas.width = canvas.offsetWidth; const H = canvas.height = 520;
    const cx = W / 2, cy = H / 2;
    ctx.fillStyle = t.surface; ctx.fillRect(0, 0, W, H);
    const branches = data.branches || []; const angle = (Math.PI * 2) / branches.length;
    const palette = [t.acc, t.sec, t.success, t.danger, "#a78bfa", "#fb923c"];
    ctx.beginPath(); ctx.arc(cx, cy, 50, 0, Math.PI * 2); ctx.fillStyle = t.accDim; ctx.fill();
    ctx.strokeStyle = t.acc; ctx.lineWidth = 1.5; ctx.stroke();
    ctx.fillStyle = t.acc; ctx.font = `600 11px 'DM Sans'`; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText((data.central_topic || "").substring(0, 16), cx, cy);
    branches.forEach((br, i) => {
      const a = angle * i - Math.PI / 2; const bx = cx + Math.cos(a) * 170, by = cy + Math.sin(a) * 140;
      const color = palette[i % palette.length];
      ctx.beginPath(); ctx.moveTo(cx + Math.cos(a) * 50, cy + Math.sin(a) * 50); ctx.lineTo(bx, by); ctx.strokeStyle = color + "66"; ctx.lineWidth = 1.5; ctx.stroke();
      ctx.beginPath(); ctx.arc(bx, by, 33, 0, Math.PI * 2); ctx.fillStyle = color + "18"; ctx.fill(); ctx.strokeStyle = color + "88"; ctx.lineWidth = 1.2; ctx.stroke();
      ctx.fillStyle = color; ctx.font = `500 10px 'DM Sans'`; ctx.fillText((br.name || "").substring(0, 12), bx, by);
      (br.subtopics || []).slice(0, 3).forEach((sub, j) => {
        const sa = a + (j - 1) * .65; const sx = bx + Math.cos(sa) * 94, sy = by + Math.sin(sa) * 78;
        ctx.beginPath(); ctx.moveTo(bx + Math.cos(sa) * 33, by + Math.sin(sa) * 33); ctx.lineTo(sx, sy); ctx.strokeStyle = color + "44"; ctx.lineWidth = 1; ctx.setLineDash([3, 3]); ctx.stroke(); ctx.setLineDash([]);
        ctx.beginPath(); if (ctx.roundRect) ctx.roundRect(sx - 42, sy - 12, 84, 24, 8); else ctx.rect(sx - 42, sy - 12, 84, 24);
        ctx.fillStyle = t.elevated; ctx.fill(); ctx.strokeStyle = color + "44"; ctx.lineWidth = 1; ctx.stroke();
        ctx.fillStyle = t.muted; ctx.font = `10px 'DM Sans'`; ctx.fillText((sub.name || "").substring(0, 13), sx, sy);
      });
    });
  }, [data, theme, t.acc, t.accDim, t.danger, t.elevated, t.muted, t.sec, t.success, t.surface]);
  return (
    <div>
      <canvas ref={ref} style={{ width: "100%", borderRadius: 14, border: `1px solid ${t.border}` }} />
      <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 14 }}>
        {data.branches?.map((br, i) => { const c = [THEMES[theme].acc, THEMES[theme].sec, THEMES[theme].success, THEMES[theme].danger, "#a78bfa", "#fb923c"][i % 6]; return <span key={i} style={{ padding: "3px 10px", borderRadius: 6, fontSize: 11, background: c + "18", color: c, border: `1px solid ${c}44`, fontFamily: "'Fira Code',monospace" }}>{br.name}</span>; })}
      </div>
    </div>
  );
}

// ── Glossary ───────────────────────────────────────────────────────────────────
function Glossary({ data, theme }) {
  const t = THEMES[theme];
  const terms = data.terms || [];
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))", gap: 16 }}>
      {terms.map((item, i) => (
        <div key={i} className="fu" style={{ animationDelay: `${i * .04}s`, background: t.surface, border: `1px solid ${t.border}`, borderRadius: 14, padding: "20px" }}>
          <div style={{ fontFamily: "'Outfit',sans-serif", fontSize: 18, fontWeight: 600, color: t.acc, marginBottom: 8 }}>{item.term}</div>
          <div style={{ fontSize: 13, lineHeight: 1.6, color: t.text, marginBottom: 12 }}>{item.definition}</div>
          {item.example && (
            <div style={{ padding: "8px 12px", background: t.elevated, borderRadius: 8, fontSize: 12, color: t.muted, borderLeft: `2px solid ${t.borderAcc}` }}>
              <em>Example:</em> {item.example}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

// ── Revision Notes ─────────────────────────────────────────────────────────────
function RevisionNotes({ data, theme }) {
  const t = THEMES[theme];
  const points = data.revision_points || [];
  return (
    <div className="fu" style={{ background: t.surface, border: `1px solid ${t.borderAcc}`, borderRadius: 14, padding: "24px" }}>
      <div style={{ fontSize: 12, letterSpacing: ".1em", textTransform: "uppercase", color: t.acc, fontFamily: "'Fira Code',monospace", marginBottom: 20 }}>High-Yield Review</div>
      <ul style={{ margin: 0, paddingLeft: 20, display: "flex", flexDirection: "column", gap: 14 }}>
        {points.map((point, i) => (
          <li key={i} style={{ fontSize: 14, lineHeight: 1.7, color: t.text }}>
            {point}
          </li>
        ))}
      </ul>
    </div>
  );
}

// ── Exam Questions ─────────────────────────────────────────────────────────────
function ExamQuestions({ data, theme }) {
  const t = THEMES[theme];
  const questions = data.exam_questions || [];
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {questions.map((q, i) => (
        <div key={i} className="fu" style={{ animationDelay: `${i * .05}s`, background: t.surface, border: `1px solid ${t.border}`, borderRadius: 14, padding: "24px" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
            <span style={{ padding: "2px 8px", borderRadius: 4, background: t.dangerDim, color: t.danger, fontSize: 10, fontFamily: "'Fira Code',monospace", textTransform: "uppercase" }}>{q.type.replace("_", " ")}</span>
          </div>
          <div style={{ fontSize: 16, fontWeight: 500, color: t.text, marginBottom: 16, lineHeight: 1.5 }}>{q.question}</div>
          <div style={{ padding: "14px 16px", background: t.elevated, border: `1px solid ${t.borderAcc}`, borderRadius: 10, marginTop: 16 }}>
            <div style={{ fontSize: 11, color: t.acc, letterSpacing: ".05em", textTransform: "uppercase", marginBottom: 8, fontFamily: "'Fira Code',monospace" }}>Ideal Answer & Rubric</div>
            <div style={{ fontSize: 13, color: t.muted, lineHeight: 1.6, marginBottom: 8 }}>{q.ideal_answer}</div>
            <div style={{ fontSize: 12, color: t.gold, fontStyle: "italic" }}>Rubric: {q.rubric}</div>
          </div>
        </div>
      ))}
    </div>
  );
}

// ── Chat ───────────────────────────────────────────────────────────────────────
function Chat({ theme, session, onClose, authHeaders }) {
  const t = THEMES[theme];
  const [msgs, setMsgs] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const bottom = useRef();
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs]);

  const send = async () => {
    if (!input.trim() || !session || loading) return;
    const msg = input.trim();
    setInput("");
    setMsgs(m => [...m, { role: "user", text: msg }]);
    setLoading(true);
    try {
      const res = await fetch(`${API}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders },
        body: JSON.stringify({
          session_id: session, message: msg,
          history: msgs.slice(-6).map(m => ({
            role: m.role === "ai" ? "assistant" : "user", content: m.text })),
        }),
      });
      const d = await res.json();
      setMsgs(m => [...m, { role: "ai",
                            text: d.reply || "Sorry, I couldn't process that.",
                            sources: d.sources || [] }]);
    } catch {
      setMsgs(m => [...m, { role: "ai", text: "Connection error." }]);
    }
    setLoading(false);
  };

  return (
    <div style={{ position: "fixed", right: 0, top: 56, width: 360,
                  height: "calc(100vh - 56px)", background: t.sidebarBg,
                  backdropFilter: "blur(20px)", borderLeft: `1px solid ${t.border}`,
                  display: "flex", flexDirection: "column", zIndex: 90 }}>
      <Row justify="space-between"
           style={{ padding: `${SPACE.md}px ${SPACE.lg}px`,
                    borderBottom: `1px solid ${t.border}`, flexShrink: 0 }}>
        <Row gap={SPACE.sm}>
          <Ic n="chat" size={15} color={t.muted} />
          <span style={{ ...TYPE.title, fontSize: 14 }}>Ask this document</span>
        </Row>
        <IconButton theme={theme} label="Close chat" size={28} onClick={onClose}>
          <Ic n="x" size={14} />
        </IconButton>
      </Row>

      <div style={{ flex: 1, overflowY: "auto", padding: SPACE.lg,
                    display: "flex", flexDirection: "column", gap: SPACE.md }}>
        {msgs.length === 0 && !loading && (
          <EmptyState theme={theme} icon={<Ic n="chat" size={20} />}
            title="Ask anything"
            body="Answers are grounded in this document's knowledge bundle and cite the pages they came from." />
        )}
        {msgs.map((m, i) => (
          <Stack key={i} gap={SPACE.xs} className="fi"
                 style={{ alignSelf: m.role === "user" ? "flex-end" : "flex-start",
                          maxWidth: "90%" }}>
            <div style={{
              padding: `10px ${SPACE.md}px`, ...TYPE.body,
              borderRadius: m.role === "user"
                ? `${RADIUS.md}px ${RADIUS.md}px 4px ${RADIUS.md}px`
                : `${RADIUS.md}px ${RADIUS.md}px ${RADIUS.md}px 4px`,
              background: m.role === "user" ? t.acc : t.surface,
              color: m.role === "user" ? t.onAcc : t.text,
              border: `1px solid ${m.role === "user" ? t.acc : t.border}`,
              whiteSpace: "pre-wrap",
            }}>{m.text}</div>
            {m.sources?.length > 0 && (
              <Row gap={SPACE.xs} style={{ flexWrap: "wrap" }}>
                {m.sources.slice(0, 4).map((src, si) => (
                  <Badge key={si} theme={theme} tone="neutral">
                    {src.replace(/\.md$/, "").split("/").pop()}
                  </Badge>
                ))}
              </Row>
            )}
          </Stack>
        ))}
        {loading && (
          <Row gap={SPACE.sm} style={{ alignSelf: "flex-start",
                 padding: `10px ${SPACE.md}px`, background: t.surface,
                 border: `1px solid ${t.border}`,
                 borderRadius: `${RADIUS.md}px ${RADIUS.md}px ${RADIUS.md}px 4px` }}>
            <Spinner theme={theme} size={13} />
            <span style={{ ...TYPE.caption, color: t.muted }}>Thinking…</span>
          </Row>
        )}
        <div ref={bottom} />
      </div>

      <Row gap={SPACE.sm} align="flex-end"
           style={{ padding: SPACE.md, borderTop: `1px solid ${t.border}`,
                    flexShrink: 0 }}>
        <textarea value={input} onChange={e => setInput(e.target.value)}
          onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) {
                              e.preventDefault(); send(); } }}
          placeholder="Ask about your document…" rows={1}
          style={{ flex: 1, background: t.sunken, border: `1px solid ${t.border}`,
                   borderRadius: RADIUS.md, padding: `10px ${SPACE.md}px`,
                   color: t.text, fontSize: 13.5, resize: "none", outline: "none",
                   lineHeight: 1.6, fontFamily: FONT.body,
                   transition: `border-color ${DUR.fast} ${EASE}` }}
          onFocus={e => (e.target.style.borderColor = t.borderAcc)}
          onBlur={e => (e.target.style.borderColor = t.border)} />
        <Button theme={theme} variant="solid" size="md" onClick={send}
                disabled={!input.trim() || loading}
                style={{ width: 38, padding: 0, flexShrink: 0 }}>
          <Ic n="send" size={14} />
        </Button>
      </Row>
    </div>
  );
}

// ── Explain Popup ──────────────────────────────────────────────────────────────
function Explain({ text, explanation, theme, onClose }) {
  const t = THEMES[theme];
  return (
    <div className="fu" style={{ position: "fixed", bottom: 24, left: "50%", transform: "translateX(-50%)", width: "min(500px,90vw)", background: t.surface, border: `1px solid ${t.borderAcc}`, borderRadius: 18, padding: "18px 22px", boxShadow: t.shadow, zIndex: 200 }}>
      <button onClick={onClose} style={{ position: "absolute", top: 12, right: 14, background: "none", border: "none", color: t.muted, cursor: "pointer", display: "flex" }}><Ic n="x" size={14} /></button>
      <div style={{ fontSize: 9, letterSpacing: ".12em", textTransform: "uppercase", color: t.acc, fontFamily: "'Fira Code',monospace", marginBottom: 8 }}>AI Explanation</div>
      <div style={{ fontSize: 11, color: t.faint, fontStyle: "italic", marginBottom: 10, padding: "4px 10px", background: t.elevated, borderRadius: 7 }}>"{text.length > 70 ? text.substring(0, 70) + "…" : text}"</div>
      {explanation
        ? <p style={{ fontSize: 13, lineHeight: 1.85, color: t.muted }}>{explanation}</p>
        : <div style={{ display: "flex", gap: 4 }}>{[0, .15, .3].map((d, i) => <div key={i} style={{ width: 5, height: 5, borderRadius: "50%", background: t.acc, animation: `pulse 1.2s ${d}s ease-in-out infinite` }} />)}</div>}
    </div>
  );
}

// ── Score popup ────────────────────────────────────────────────────────────────
function ScoreAnim({ score, milestone }) {
  const col = milestone ? "#FFEDA8" : "#6ee7b7";
  return (
    <div style={{ position: "fixed", top: "18%", left: "50%", zIndex: 600, pointerEvents: "none", animation: "scoreFloat 2.2s ease forwards" }}>
      <div style={{ padding: milestone ? "12px 24px" : "8px 18px", borderRadius: 14, background: milestone ? "rgba(255,237,168,0.15)" : "rgba(110,231,183,0.15)", border: `1px solid ${col}44`, color: col, fontFamily: "'DM Sans',sans-serif", fontWeight: 700, fontSize: milestone ? 18 : 14, whiteSpace: "nowrap" }}>
        {milestone ? `${score} points — incredible!` : "+1 correct"}
      </div>
    </div>
  );
}

// ── Unique Header ──────────────────────────────────────────────────────────────
function Header({ theme, setTheme, user, result, chatOpen, setChatOpen,
                 setSettings, setView, sidebarOpen, setSidebarOpen }) {
  const t = THEMES[theme];
  return (
    <Row gap={SPACE.sm}
      style={{ height: 56, padding: `0 ${SPACE.md}px`,
               borderBottom: `1px solid ${t.border}`, background: t.sidebarBg,
               backdropFilter: "blur(20px)", position: "relative", zIndex: 10,
               flexShrink: 0 }}>
      <IconButton theme={theme} label={sidebarOpen ? "Hide history" : "Show history"}
                  onClick={() => setSidebarOpen(o => !o)}>
        <Ic n="menu" size={15} />
      </IconButton>

      <Row gap={SPACE.sm} style={{ cursor: "pointer" }} onClick={() => setView("home")}>
        <div style={{ width: 26, height: 26, borderRadius: RADIUS.sm,
                      background: t.acc, display: "flex", alignItems: "center",
                      justifyContent: "center", flexShrink: 0 }}>
          <Ic n="brand" size={15} color={t.onAcc} />
        </div>
        <span style={{ fontFamily: FONT.display, fontSize: 16, fontWeight: 700,
                       letterSpacing: "-.02em" }}>
          Study
        </span>
      </Row>

      <div style={{ marginLeft: "auto" }} />
      <Row gap={SPACE.xs}>
        <Badge theme={theme} tone="neutral" title="Study points">
          <Ic n="trophy" size={11} /> {user?.score ?? 0}
        </Badge>
        {result && (
          <Button theme={theme} size="sm"
                  variant={chatOpen ? "solid" : "ghost"}
                  icon={<Ic n="chat" size={13} />}
                  onClick={() => setChatOpen(o => !o)}>Chat</Button>
        )}
        <IconButton theme={theme}
          label={theme === "dark" ? "Switch to light" : "Switch to dark"}
          onClick={() => setTheme(th => (th === "dark" ? "light" : "dark"))}>
          <Ic n={theme === "dark" ? "sun" : "moon"} size={15} />
        </IconButton>
        <IconButton theme={theme} label="Settings" onClick={() => setSettings(true)}>
          <Ic n="settings" size={15} />
        </IconButton>
        <IconButton theme={theme} label="New document" onClick={() => setView("home")}>
          <Ic n="plus" size={15} />
        </IconButton>
      </Row>
    </Row>
  );
}

export default function App() {
  const [token, setToken] = useState(localStorage.getItem("token"));
  const [theme, setTheme] = useState("dark");
  const [user, setUser] = useState({ name: "Student", score: 0 });

  // Memoised: a fresh object literal each render made every effect that
  // depends on it re-run on every render.
  const authHeaders = useMemo(
    () => (token ? { Authorization: `Bearer ${token}` } : {}), [token]);
  const [view, setView] = useState("home");
  const [result, setResult] = useState(null);
  const [session, setSession] = useState(null);
  const [mode, setMode] = useState("notes");
  // `${session}:${mode}` -> generated payload, so re-selecting a format
  // never hits the network twice in one session.
  const [cache, setCache] = useState({});
  const [availableModes, setAvailableModes] = useState([]);
  // A failed request used to leave the user back on the upload screen with
  // no explanation, because only thrown network errors were surfaced and an
  // HTTP error status was silently ignored.
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);
  const [fileCount, setFileCount] = useState(1);
  const [history, setHistory] = useState([]);
  const [chatOpen, setChatOpen] = useState(false);
  const [settings, setSettings] = useState(false);

  const [explainText, setExplainText] = useState("");
  const [explainData, setExplainData] = useState(undefined);
  const [score, setScore] = useState(0);
  const [scorePopup, setScorePopup] = useState(null);
  const [sidebarW, setSidebarW] = useState(240);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [prefs, setPrefs] = useState({ noteDetail: 2, flashcardCount: 15, quizCount: 10 });
  const dragging = useRef(false);
  const t = THEMES[theme];

  useEffect(() => { injectCSS(theme); }, [theme]);
  useEffect(() => {
    const fetchHistory = async () => {
      if (!token) return;
      try {
        const res = await fetch(`${API}/api/history`, { headers: authHeaders });
        if (res.ok) setHistory(await res.json());
      } catch (err) { console.error("History fetch failed:", err); }
    };
    fetchHistory();
  }, [result, token, authHeaders]);
  useEffect(() => {
    const onMove = e => { if (dragging.current) setSidebarW(Math.max(160, Math.min(380, e.clientX))); };
    const onUp = () => { dragging.current = false; };
    window.addEventListener("mousemove", onMove); window.addEventListener("mouseup", onUp);
    return () => { window.removeEventListener("mousemove", onMove); window.removeEventListener("mouseup", onUp); };
  }, []);

  const errorFrom = async (res, fallback) => {
    try {
      const body = await res.json();
      const detail = body?.detail;
      if (typeof detail === "string") return detail;
      if (detail) return JSON.stringify(detail);
    } catch { /* not JSON */ }
    return `${fallback} (HTTP ${res.status})`;
  };

  const handleGenerate = async (files, m) => {
    setFileCount(files.length); setLoading(true); setMode(m); setError(null);
    try {
      const fd = new FormData();
      fd.append("file", files[0]);
      fd.append("mode", m);
      fd.append("detail", ["", "brief", "standard", "in-depth"][prefs.noteDetail]);
      fd.append("flashcard_count", prefs.flashcardCount);
      fd.append("quiz_count", prefs.quizCount);
      const res = await fetch(`${API}/api/upload`, { method: "POST", headers: { ...authHeaders }, body: fd });
      if (res.ok) {
        const d = await res.json();
        setResult(d); setSession(d.session_id); setView("result");
        setCache({ [`${d.session_id}:${m}`]: d });
        setAvailableModes([m, ...(d.figures?.length ? ["figures"] : [])]);
      }
      else setError(await errorFrom(res, "Could not generate study material."));
    } catch (e) {
      setError(`Could not reach the server: ${e.message}`);
    }
    setLoading(false);
  };

  const handleScore = (points) => {
    const newScore = score + points;
    setScore(newScore);
    setUser(u => ({ ...u, score: newScore }));
    setScorePopup({ score: newScore, milestone: newScore % 10 === 0 });
    setTimeout(() => setScorePopup(null), 2400);
  };

  const handleExplain = async (text) => {
    if (!text || text.length < 3) return;
    if (!session) {
      // Show explain popup with a note that no session is loaded
      setExplainText(text);
      setExplainData("No document session loaded. Upload a PDF first to get AI explanations.");
      return;
    }
    setExplainText(text);
    setExplainData(null); // null = loading
    try {
      const res = await fetch(`${API}/api/explain`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders },
        body: JSON.stringify({ session_id: session, selected_text: text })
      });
      const d = await res.json();
      setExplainData(d.explanation || "No explanation available.");
    } catch {
      setExplainData("Could not load explanation. Please check your connection.");
    }
  };

  const loadHistoryItem = async h => {
    // Read back what was already generated. This used to POST /api/reload,
    // which re-ran the model on every click -- slow, costly, and it produced
    // different content each time you opened the same document.
    setSession(h.session_id);
    setMode(h.mode);
    setView("result");
    setCache({});
    setError(null);

    const key = `${h.session_id}:${h.mode}`;
    setLoading(true);
    try {
      const stored = await fetch(`${API}/api/material/${h.session_id}/${h.mode}`,
                                 { headers: authHeaders });
      if (stored.ok) {
        const d = await stored.json();
        setResult(d);
        setCache({ [key]: d });
      } else {
        // Nothing stored for that format: generate it once, then cache it.
        const detail = ["", "brief", "standard", "in-depth"][prefs.noteDetail];
        const res = await fetch(`${API}/api/reload`, {
          method: "POST",
          headers: { "Content-Type": "application/json", ...authHeaders },
          body: JSON.stringify({ session_id: h.session_id, mode: h.mode, detail,
                                 flashcard_count: prefs.flashcardCount,
                                 quiz_count: prefs.quizCount }),
        });
        if (res.ok) { const d = await res.json(); setResult(d); setCache({ [key]: d }); }
        else setError(await errorFrom(res, "Could not open that document."));
      }
    } catch (e) {
      setError(`Could not reach the server: ${e.message}`);
    }
    setLoading(false);

    // Tell the tab bar which formats are already available, so the user can
    // see which ones are instant and which will need generating.
    try {
      const res = await fetch(`${API}/api/materials/${h.session_id}`,
                              { headers: authHeaders });
      if (res.ok) setAvailableModes((await res.json()).modes || []);
    } catch { setAvailableModes([h.mode]); }
  };

  // Formats are cached in memory and persisted server-side, so a format you
  // already have shows instantly. Only a format that has never been generated
  // costs a model call. Regenerating on every tab click was slow and unstable
  // -- the model returns different content each time it runs.
  const cacheKey = (sid, m) => `${sid}:${m}`;

  const remember = useCallback((sid, m, data) => {
    setCache(c => ({ ...c, [`${sid}:${m}`]: data }));
    setAvailableModes(a => (a.includes(m) ? a : [...a, m]));
  }, []);

  const switchMode = async (m) => {
    if (!session) { setMode(m); return; }
    setMode(m);

    const hit = cache[cacheKey(session, m)];
    if (hit) { setResult(hit); return; }        // instant: no network at all

    // Generated on an earlier visit? Read it back instead of remaking it.
    try {
      const stored = await fetch(`${API}/api/material/${session}/${m}`,
                                 { headers: authHeaders });
      if (stored.ok) {
        const d = await stored.json();
        setResult(d); remember(session, m, d);
        return;
      }
    } catch { /* fall through and generate it */ }

    setLoading(true);
    try {
      const detail = ["", "brief", "standard", "in-depth"][prefs.noteDetail] || "standard";
      const res = await fetch(`${API}/api/reload`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders },
        body: JSON.stringify({ session_id: session, mode: m, detail,
                               flashcard_count: prefs.flashcardCount,
                               quiz_count: prefs.quizCount }),
      });
      if (res.ok) {
        const d = await res.json();
        setResult(d); remember(session, m, d);
      } else {
        setError(await errorFrom(res, `Could not generate the ${m} format.`));
      }
    } catch (e) {
      setError(`Could not reach the server: ${e.message}`);
    }
    setLoading(false);
  };

  const deleteHistoryItem = async (sid, e) => {
    e.stopPropagation();
    await fetch(`${API}/api/history/${sid}`, { method: "DELETE", headers: authHeaders });
    setHistory(h => h.filter(x => x.session_id !== sid));
    if (session === sid) { setView("home"); setResult(null); }
  };

  const exportMd = () => {
    if (!result) return;
    const md = `# ${result.title}\n\n> ${result.summary}\n\n**Subject:** ${result.subject}\n\n---\n\n${(result.sections || []).map(s => `## ${s.heading}\n\n${s.content}`).join("\n\n")}`;
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([md], { type: "text/markdown" })); a.download = "notes.md"; a.click();
  };

  const exportOkf = async () => {
    if (!session) return;
    try {
      const res = await fetch(`${API}/api/export/okf/${session}`, { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        const a = document.createElement("a");
        a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
        a.download = `study_session_${session}.okf.json`;
        a.click();
      }
    } catch (err) { console.error("Export OKF failed:", err); }
  };

  // Google's Open Knowledge Format: a zip of the markdown concept tree, which
  // is what an agent ingests. The Data Package export above is the tabular one.
  const exportOkfAgent = async () => {
    if (!session) return;
    try {
      const res = await fetch(`${API}/api/export/okf-agent/${session}/bundle`, { headers: authHeaders });
      if (!res.ok) { console.error("Export OKF bundle failed:", res.status); return; }
      const blob = await res.blob();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `study_session_${session}.okf.zip`;
      a.click();
      URL.revokeObjectURL(a.href);
    } catch (err) { console.error("Export OKF bundle failed:", err); }
  };

  if (!token) {
    return (
      <div style={{ display: "flex", flexDirection: "column", height: "100vh", background: t.bg, overflow: "hidden", position: "relative" }}>
        <AuthScreen theme={theme} THEMES={THEMES} setToken={setToken} />
      </div>
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100vh", background: t.bg, overflow: "hidden", position: "relative" }}>
      {scorePopup && <ScoreAnim score={scorePopup.score} milestone={scorePopup.milestone} />}

      <Header
        theme={theme} setTheme={setTheme} user={user} result={result}
        chatOpen={chatOpen} setChatOpen={setChatOpen} setSettings={setSettings}
        setView={setView}
        sidebarOpen={sidebarOpen} setSidebarOpen={setSidebarOpen}
      />

      {/* Body */}
      <div style={{ display: "flex", flex: 1, overflow: "hidden", position: "relative", zIndex: 1 }}>
        {sidebarOpen && (
          <div className="si" style={{ width: sidebarW, borderRight: `1px solid ${t.border}`, background: t.sidebarBg, backdropFilter: "blur(20px)", display: "flex", flexDirection: "column", flexShrink: 0, overflow: "hidden", position: "relative" }}>
            <div style={{ flex: 1, overflowY: "auto", padding: "12px 10px" }}>
              <button onClick={() => { setView("home"); setResult(null); setSession(null); setChatOpen(false); }}
                style={{ display: "flex", alignItems: "center", gap: 9, width: "100%", padding: "9px 12px", borderRadius: 10, border: "none", cursor: "pointer", fontSize: 13, fontWeight: 500, background: view === "home" ? t.accDim : "transparent", color: view === "home" ? t.acc : t.muted, transition: "all .15s", marginBottom: 10, borderLeft: view === "home" ? `2px solid ${t.acc}` : "2px solid transparent" }}
                onMouseEnter={e => { if (view !== "home") e.currentTarget.style.background = t.elevated; }} onMouseLeave={e => { if (view !== "home") e.currentTarget.style.background = "transparent"; }}>
                <Ic n="plus" size={14} /> New session
              </button>
              <div style={{ height: 1, background: t.border, margin: "4px 0 10px" }} />
              {history.length > 0 && (
                <div>
                  <div style={{ padding: "4px 10px 8px", fontSize: 9, letterSpacing: ".1em", textTransform: "uppercase", color: t.faint, fontFamily: "'Fira Code',monospace" }}>Recent</div>
                  {history.map(h => (
                    <div key={h.session_id} onClick={() => loadHistoryItem(h)}
                      style={{ display: "flex", alignItems: "flex-start", gap: 6, padding: "8px 10px", borderRadius: 10, cursor: "pointer", marginBottom: 3, transition: "all .15s", background: session === h.session_id ? t.accDim : "transparent", borderLeft: session === h.session_id ? `2px solid ${t.acc}` : "2px solid transparent" }}
                      onMouseEnter={e => { if (session !== h.session_id) e.currentTarget.style.background = t.elevated; }} onMouseLeave={e => { if (session !== h.session_id) e.currentTarget.style.background = "transparent"; }}>
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ fontSize: 12, fontWeight: 500, color: session === h.session_id ? t.acc : t.text, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", marginBottom: 4 }}>{h.title}</div>
                        <div style={{ display: "flex", gap: 5, alignItems: "center" }}>
                          <span style={{ padding: "1px 6px", borderRadius: 4, fontSize: 9, fontFamily: "'Fira Code',monospace", background: t.accDim, color: t.acc }}>{h.mode}</span>
                          <span style={{ fontSize: 10, color: t.faint, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{h.subject}</span>
                        </div>
                      </div>
                      <button onClick={e => deleteHistoryItem(h.session_id, e)} style={{ background: "none", border: "none", color: "transparent", cursor: "pointer", display: "flex", padding: 3, borderRadius: 5, transition: "all .15s", flexShrink: 0 }}
                        onMouseEnter={e => { e.currentTarget.style.color = t.danger; e.currentTarget.style.background = t.dangerDim; }} onMouseLeave={e => { e.currentTarget.style.color = "transparent"; e.currentTarget.style.background = "transparent"; }}>
                        <Ic n="trash" size={11} />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div onMouseDown={() => { dragging.current = true; }} style={{ position: "absolute", right: 0, top: 0, bottom: 0, width: 4, cursor: "col-resize", zIndex: 5 }}
              onMouseEnter={e => e.target.style.background = t.acc + "55"} onMouseLeave={e => { if (!dragging.current) e.target.style.background = "transparent"; }} />
          </div>
        )}

        <div style={{ flex: 1, overflowY: "auto", paddingRight: chatOpen && session ? 360 : 0, transition: "padding-right .3s" }}>
          {error && (
            <Row className="fi" gap={SPACE.md} align="flex-start"
                 style={{ margin: `${SPACE.lg}px 5vw 0`, padding: SPACE.lg,
                          border: `1px dashed ${t.borderAcc}`,
                          borderRadius: RADIUS.md, background: t.surface }}>
              <Ic n="x" size={15} color={t.text} style={{ marginTop: 2, flexShrink: 0 }} />
              <Stack gap={2} style={{ flex: 1 }}>
                <span style={{ ...TYPE.body, fontWeight: 600 }}>That didn't work</span>
                <span style={{ ...TYPE.caption, color: t.muted }}>{error}</span>
              </Stack>
              <IconButton theme={theme} label="Dismiss" size={26}
                          onClick={() => setError(null)}>
                <Ic n="x" size={13} />
              </IconButton>
            </Row>
          )}
          {!loading && view === "home" && <Upload theme={theme} onGenerate={handleGenerate} prefs={prefs} setPrefs={setPrefs} />}
          {loading && <Loading theme={theme} fileCount={fileCount} />}
          {!loading && view === "result" && result && (
            <div style={{ padding: `${SPACE["3xl"]}px 5vw`, maxWidth: 980, margin: "0 auto" }}>
              <Stack gap={SPACE.lg} className="fu" style={{ marginBottom: SPACE["2xl"] }}>
                <Row justify="space-between" align="flex-start" gap={SPACE.lg}
                     style={{ flexWrap: "wrap" }}>
                  <Stack gap={SPACE.sm}>
                    <h1 style={{ ...TYPE.h2 }}>{result.title}</h1>
                    <Row gap={SPACE.sm} style={{ flexWrap: "wrap" }}>
                      <Badge theme={theme} tone="solid">{result.mode}</Badge>
                      {result.subject && (
                        <span style={{ ...TYPE.caption, color: t.muted }}>{result.subject}</span>
                      )}
                      {result.filename && (
                        <span style={{ ...TYPE.meta, color: t.faint }}>{result.filename}</span>
                      )}
                    </Row>
                  </Stack>
                  <Row gap={SPACE.sm} style={{ flexWrap: "wrap" }}>
                    <Button theme={theme} size="sm" variant="outline" onClick={exportOkfAgent}
                            title="Google Open Knowledge Format v0.1 — markdown concept tree"
                            icon={<Ic n="download" size={13} />}>OKF bundle</Button>
                    <Button theme={theme} size="sm" variant="ghost" onClick={exportOkf}
                            title="Frictionless Data Package — tabular JSON"
                            icon={<Ic n="file" size={13} />}>Data Package</Button>
                    <Button theme={theme} size="sm" variant="ghost" onClick={exportMd}
                            icon={<Ic n="download" size={13} />}>Markdown</Button>
                  </Row>
                </Row>

                {result.summary && (
                  <div style={{ padding: `${SPACE.md}px ${SPACE.lg}px`,
                                borderLeft: `2px solid ${t.borderAcc}`,
                                background: t.surface,
                                borderRadius: `0 ${RADIUS.md}px ${RADIUS.md}px 0`,
                                ...TYPE.body, color: t.muted }}>
                    {result.summary}
                  </div>
                )}

                <Tabs theme={theme} value={mode} onChange={switchMode} tabs={
                  [
                    { id: "notes", label: "Notes", icon: <Ic n="file" size={13} /> },
                    { id: "flashcards", label: "Flashcards", icon: <Ic n="card" size={13} /> },
                    { id: "quiz", label: "Quiz", icon: <Ic n="quiz" size={13} /> },
                    { id: "mindmap", label: "Mind map", icon: <Ic n="map" size={13} /> },
                    { id: "glossary", label: "Glossary", icon: <Ic n="book" size={13} /> },
                    { id: "revision", label: "Revision", icon: <Ic n="zap" size={13} /> },
                    { id: "exam", label: "Exam", icon: <Ic n="sparkle" size={13} /> },
                  ].map(tab => ({
                    ...tab,
                    // A filled dot means it is already generated, so selecting
                    // it is instant; no dot means it will be generated on click.
                    label: (
                      <>
                        {tab.label}
                        {availableModes.includes(tab.id) && (
                          <span title="Already generated"
                                style={{ width: 4, height: 4, borderRadius: "50%",
                                         background: "currentColor", opacity: .5,
                                         marginLeft: 2, flexShrink: 0 }} />
                        )}
                      </>
                    ),
                  }))
                } />
              </Stack>
              {mode === "notes" && <Notes data={result} theme={theme} onExplain={handleExplain} />}
              {mode === "flashcards" && <Flashcards data={result} theme={theme} />}
              {mode === "quiz" && <Quiz data={result} theme={theme} onScore={handleScore} />}
              {mode === "mindmap" && <MindMap data={result} theme={theme} />}
              {mode === "glossary" && <Glossary data={result} theme={theme} />}
              {mode === "revision" && <RevisionNotes data={result} theme={theme} />}
              {mode === "exam" && <ExamQuestions data={result} theme={theme} />}
              {!["notes", "flashcards", "quiz", "mindmap", "glossary",
                 "revision", "exam"].includes(mode) && (
                <EmptyState theme={theme} icon={<Ic n="file" size={20} />}
                  title="Nothing to show for this format"
                  body="Pick a study format above to generate it for this document." />
              )}
            </div>
          )}
        </div>
      </div>

      {chatOpen && session && <Chat theme={theme} session={session} onClose={() => setChatOpen(false)} authHeaders={authHeaders} />}
      {explainText && explainData !== undefined && (
        <Explain text={explainText} explanation={explainData} theme={theme} onClose={() => { setExplainText(""); setExplainData(undefined); }} />
      )}
      {settings && <Settings onClose={() => setSettings(false)} theme={theme} setTheme={th => setTheme(th)} user={user} setUser={setUser} prefs={prefs} setPrefs={setPrefs} />}

    </div>
  );
}