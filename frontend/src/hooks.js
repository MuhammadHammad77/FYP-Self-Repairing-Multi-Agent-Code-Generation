// Module M4 – Web interface: data loading hooks – owner: Muhammad Hammad – implements FR-UI-04 (polling, decision D6)
import { useCallback, useEffect, useRef, useState } from "react";

// Loads data when the page opens and again when `deps` change. With intervalMs it also polls.
// After an error the last good data stays on the page.
export function useLoad(load, deps = [], intervalMs = 0) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const latest = useRef(0);

  const reload = useCallback(async () => {
    const id = ++latest.current; // an older, slower answer must not replace a newer one
    try {
      const data = await load();
      if (id === latest.current) setState({ data, error: null, loading: false });
    } catch (error) {
      if (id === latest.current) setState((s) => ({ data: s.data, error, loading: false }));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  useEffect(() => {
    let timer;
    let stopped = false;
    const run = async () => {
      await reload();
      if (intervalMs && !stopped) timer = setTimeout(run, intervalMs);
    };
    run();
    return () => {
      stopped = true;
      latest.current++;
      clearTimeout(timer);
    };
  }, [reload, intervalMs]);

  return { ...state, reload };
}

// Runs one action (e.g. a form submit): blocks double clicks and keeps the error message.
export function useAction(action) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const run = async (...args) => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await action(...args);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  return { run, busy, error };
}
