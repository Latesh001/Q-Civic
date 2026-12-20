import React, { useState } from "react";
import { Mic, MicOff } from "lucide-react";

interface VoiceInputProps {
  language: "en" | "te" | "hi";
  onTranscript: (text: string) => void;
  label?: string;
}

const LANG_LOCALES: Record<string, string> = {
  en: "en-IN",
  te: "te-IN",
  hi: "hi-IN",
};

export const VoiceInput: React.FC<VoiceInputProps> = ({ language, onTranscript, label = "Voice Description" }) => {
  const [listening, setListening] = useState(false);
  const [status, setStatus] = useState<string>("");

  const toggleVoice = () => {
    const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setStatus("Speech recognition unavailable in this browser; please type description.");
      return;
    }
    const rec = new SpeechRecognition();
    rec.lang = LANG_LOCALES[language] || "en-IN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;

    setListening(true);
    setStatus("Listening...");
    rec.onresult = (event: any) => {
      const text = event.results?.[0]?.[0]?.transcript || "";
      if (text) onTranscript(text);
      setStatus("Captured voice transcript.");
      setListening(false);
    };
    rec.onerror = () => {
      setStatus("Could not capture audio; type or retry.");
      setListening(false);
    };
    rec.onend = () => setListening(false);
    rec.start();
  };

  return (
    <div className="flex items-center gap-2">
      <button
        type="button"
        onClick={toggleVoice}
        className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition ${
          listening
            ? "bg-red-600 text-white border-red-600 animate-pulse"
            : "bg-white dark:bg-slate-800 border-slate-300 dark:border-slate-700 hover:bg-slate-50"
        }`}
      >
        {listening ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5" />}
        {label}
      </button>
      {status && <span className="text-xs text-slate-500">{status}</span>}
    </div>
  );
};
