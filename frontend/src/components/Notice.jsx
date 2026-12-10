// Bandeau de succès ou d'erreur, qui disparaît tout seul après un succès
import { useEffect } from "react";

export default function Notice({ notice, onDone }) {
  useEffect(() => {
    if (notice?.type === "ok") {
      const t = setTimeout(onDone, 5000);
      return () => clearTimeout(t);
    }
  }, [notice, onDone]);

  if (!notice) return null;
  return (
    <div className={notice.type === "ok" ? "form-ok" : "form-error"} role="status">
      {notice.text}
    </div>
  );
}
