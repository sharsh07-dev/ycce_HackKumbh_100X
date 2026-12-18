/**
 * Real-time Firebase Realtime Database SSE listener for Node.js (native fetch stream).
 * Emits only live transitions/new events after initial snapshot.
 */

const DEFAULT_RTDB_URL = 'https://hackkumbh-default-rtdb.firebaseio.com/aquasentinel/live_signal.json';

export function startFirebaseLiveWatcher({ url = DEFAULT_RTDB_URL, onSignal, onStatus }) {
  let stopped = false;
  let controller = null;
  let lastEventId = null;
  let hasInitialFrame = false;

  const connect = async () => {
    while (!stopped) {
      controller = new AbortController();
      try {
        onStatus?.('connecting');
        const resp = await fetch(url, {
          headers: { Accept: 'text/event-stream' },
          signal: controller.signal,
        });
        if (!resp.ok || !resp.body) {
          throw new Error(`RTDB SSE HTTP ${resp.status}`);
        }
        onStatus?.('connected');

        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        let currentEvent = '';

        while (!stopped) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split(/\r?\n/);
          buffer = lines.pop() ?? '';

          for (const line of lines) {
            if (line.startsWith('event:')) {
              currentEvent = line.slice(6).trim();
            } else if (line.startsWith('data:')) {
              const rawJson = line.slice(5).trim();
              if (!rawJson || currentEvent === 'keep-alive' || currentEvent === 'cancel') continue;
              if (currentEvent === 'put' || currentEvent === 'patch') {
                try {
                  const parsed = JSON.parse(rawJson);
                  const payload = parsed?.data;
                  if (payload && typeof payload === 'object' && payload.mode) {
                    const evtId = payload.event_id || `${payload.mode}_${payload.triggered_at || ''}`;
                    const isFirst = !hasInitialFrame;
                    hasInitialFrame = true;
                    if (!isFirst && evtId !== lastEventId) {
                      lastEventId = evtId;
                      onSignal?.(payload);
                    } else if (isFirst) {
                      lastEventId = evtId;
                    }
                  }
                } catch {
                  // ignore malformed SSE frame
                }
              }
            }
          }
        }
      } catch (err) {
        if (stopped) break;
        onStatus?.('reconnecting', err instanceof Error ? err.message : String(err));
      }

      if (!stopped) {
        await new Promise((r) => setTimeout(r, 3000));
      }
    }
  };

  void connect();

  return () => {
    stopped = true;
    controller?.abort();
  };
}
