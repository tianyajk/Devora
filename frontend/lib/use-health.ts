import { useCallback, useEffect, useRef, useState } from "react";
import { type Check, readHealth } from "./health";

export function useHealth() {
  const [checks, setChecks] = useState<Check[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const pending = useRef(false);

  const check = useCallback(async (trigger: Check["trigger"]) => {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    try {
      const result = await readHealth(trigger);
      setChecks(previous => [result, ...previous].slice(0, 20));
      setError(false);
    } catch {
      setError(true);
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void check("自动");
    const timer = setInterval(() => void check("自动"), 30000);
    return () => clearInterval(timer);
  }, [check]);

  return { checks, busy, error, refresh: () => check("手动") };
}
