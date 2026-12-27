"use client";

import { useEffect, useState } from "react";

type Msg = { direction: string; text: string };
type Recognition = {
  lang: string; start: () => void;
  onresult: (e: { results: { [i: number]: { [i: number]: { transcript: string } } } }) => void;
  onerror: () => void; onend: () => void;
};
const LANG: Record<string, string> = { hi: "hi-IN", ta: "ta-IN" };

function speak(text: string) {
  const u = new SpeechSynthesisUtterance(text);
  u.lang = /[\u0B80-\u0BFF]/.test(text) ? "ta-IN" : /[\u0900-\u097F]/.test(text) ? "hi-IN" : "en-IN";
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(u);
}

export default function CallPanel({ apiUrl, apiKey, id, language, onClose }: {
  apiUrl: string; apiKey: string; id: string; language: string | null; onClose: () => void;
}) {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [status, setStatus] = useState("");
  const headers = { "X-Ops-Key": apiKey, "Content-Type": "application/json" };

  async function load() {
    const r = await fetch(`${apiUrl}/api/ops/conversations/${id}/messages`, { headers });
    if (!r.ok) { setStatus("Could not load the conversation."); return []; }
    const data: Msg[] = await r.json();
    setMessages(data);
    return data;
  }

  useEffect(() => {
    const timer = setTimeout(load, 0);
    return () => { clearTimeout(timer); window.speechSynthesis.cancel(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  async function call() {
    const started = await fetch(`${apiUrl}/api/ops/conversations/${id}/call`, { method: "POST", headers });
    if (!started.ok) { setStatus("This customer cannot be called."); return; }
    const last = [...(await load())].reverse().find((m) => m.direction === "OUTBOUND");
    speak(last?.text ?? "Hello, we could not deliver your parcel. When should we come again?");
    setStatus("Calling. When the message ends, press Speak.");
  }

  function listen() {
    const w = window as unknown as Record<string, new () => Recognition>;
    const Api = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!Api) { setStatus("Voice input needs Chrome or Edge."); return; }
    window.speechSynthesis.cancel();
    const rec = new Api();
    rec.lang = LANG[language ?? ""] ?? "en-IN";
    rec.onresult = async (e) => {
      const text = e.results[0][0].transcript;
      setStatus(`Heard: ${text}`);
      const r = await fetch(`${apiUrl}/api/conversations/${id}/messages`, {
        method: "POST", headers, body: JSON.stringify({ text }),
      });
      const data = await r.json();
      if (data.reply) speak(data.reply);
      else setStatus("No automatic reply for this conversation.");
      load();
    };
    rec.onerror = () => setStatus("I couldn't hear that. Try again.");
    rec.onend = () => {};
    rec.start();
    setStatus("Listening…");
  }

  return (
    <section className="rounded-2xl border bg-white p-6 shadow-sm">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-bold">Conversation and voice call</h2>
        <button onClick={onClose} className="text-sm underline">Close</button>
      </div>
      <div className="mt-3 max-h-64 space-y-2 overflow-y-auto text-sm">
        {messages.map((m, i) => (
          <p key={i}><b>{m.direction === "OUTBOUND" ? "Agent" : "Customer"}:</b> {m.text}</p>
        ))}
      </div>
      <div className="mt-4 flex gap-3">
        <button onClick={call} className="rounded-lg border px-4 py-2 font-semibold">📞 Call</button>
        <button onClick={listen} className="rounded-lg border px-4 py-2 font-semibold">🎤 Speak</button>
      </div>
      <p className="mt-2 text-sm text-slate-600">{status}</p>
      <p className="mt-1 text-xs text-slate-500">Browser voice call (demo). No phone number is dialled.</p>
    </section>
  );
}
