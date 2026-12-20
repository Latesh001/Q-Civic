import React, { useRef, useState } from "react";
import { Camera, Upload, X } from "lucide-react";

interface CameraCaptureProps {
  onImageSelected: (file: File, previewUrl: string) => void;
  captureLabel?: string;
  uploadLabel?: string;
}

export const CameraCapture: React.FC<CameraCaptureProps> = ({
  onImageSelected,
  captureLabel = "Capture Camera Photo",
  uploadLabel = "Upload Existing Photo",
}) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const cameraInputRef = useRef<HTMLInputElement | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [preview, setPreview] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setStreaming(false);
  };

  const startLiveCamera = async () => {
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      cameraInputRef.current?.click();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
      streamRef.current = stream;
      setStreaming(true);
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
        }
      }, 60);
    } catch {
      // Fall back to mobile file camera input
      cameraInputRef.current?.click();
    }
  };

  const takeSnapshot = () => {
    if (!videoRef.current) return;
    const canvas = document.createElement("canvas");
    canvas.width = videoRef.current.videoWidth || 640;
    canvas.height = videoRef.current.videoHeight || 480;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(videoRef.current, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((blob) => {
      if (!blob) return;
      const file = new File([blob], `camera-capture-${Date.now()}.jpg`, { type: "image/jpeg" });
      const url = URL.createObjectURL(file);
      setPreview(url);
      onImageSelected(file, url);
      stopCamera();
    }, "image/jpeg", 0.92);
  };

  const handleFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const url = URL.createObjectURL(file);
    setPreview(url);
    onImageSelected(file, url);
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={startLiveCamera}
          className="inline-flex items-center gap-2 px-3 py-2 rounded-lg bg-civic-600 text-white text-sm font-medium hover:bg-civic-700 transition"
        >
          <Camera className="w-4 h-4" />
          {captureLabel}
        </button>

        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm font-medium hover:bg-slate-50 dark:hover:bg-slate-700 transition"
        >
          <Upload className="w-4 h-4" />
          {uploadLabel}
        </button>

        <input
          ref={cameraInputRef}
          type="file"
          accept="image/*"
          capture="environment"
          className="hidden"
          onChange={handleFile}
        />
        <input
          ref={fileInputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="hidden"
          onChange={handleFile}
        />
      </div>

      {error && <p className="text-xs text-red-600">{error}</p>}

      {streaming && (
        <div className="relative rounded-xl overflow-hidden border border-slate-300 dark:border-slate-700 bg-black max-w-md">
          <video ref={videoRef} autoPlay playsInline className="w-full h-56 object-cover" />
          <div className="p-2 flex justify-between bg-slate-900/90">
            <button
              type="button"
              onClick={takeSnapshot}
              className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold"
            >
              Take Snapshot
            </button>
            <button
              type="button"
              onClick={stopCamera}
              className="px-3 py-1.5 rounded-lg bg-slate-700 text-white text-xs inline-flex items-center gap-1"
            >
              <X className="w-3.5 h-3.5" /> Cancel
            </button>
          </div>
        </div>
      )}

      {preview && (
        <div className="relative inline-block">
          <img
            src={preview}
            alt="Evidence preview"
            className="h-36 w-52 object-cover rounded-lg border border-slate-200 dark:border-slate-700"
          />
          <span className="mt-1 block text-xs text-emerald-600 dark:text-emerald-400 font-medium">
            Photo attached & ready for AI/Quantum verification
          </span>
        </div>
      )}
    </div>
  );
};
