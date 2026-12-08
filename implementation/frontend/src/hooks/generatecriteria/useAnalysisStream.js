import { useEffect, useReducer, useRef } from 'react';
import config from '../../config';

const initialStreamState = {
  events: [],
  streamStatus: 'idle',
  tokenUsage: null,
};

function streamReducer(state, action) {
  switch (action.type) {
    case 'RESET':
      return { events: [], streamStatus: 'connecting', tokenUsage: null };
    case 'EVENT': {
      const next = { ...state, events: [...state.events, action.payload], streamStatus: 'streaming' };
      if (action.payload.type === 'token_usage' && action.payload.data) {
        next.tokenUsage = action.payload.data;
      }
      return next;
    }
    case 'COMPLETE':
      return { ...state, streamStatus: 'complete' };
    case 'CANCELLED':
      return { ...state, streamStatus: 'cancelled' };
    case 'ERROR':
      if (state.streamStatus === 'complete' || state.streamStatus === 'cancelled') {
        return state;
      }
      return { ...state, streamStatus: 'error' };
    default:
      return state;
  }
}

/**
 * Opens an SSE connection to the backend stream endpoint for the given analysis.
 * Only connects while `isRunning` is true.
 *
 * @param {number|null} analysisId
 * @param {boolean} isRunning  - connect only when the analysis is in progress
 * @param {() => Promise<string|null>|string|null} getAccessToken - returns the current
 *   JWT access token; may be async so an expired token can be refreshed before connecting
 * @param {number} reconnectNonce - bump to force a reconnect (e.g. after a stream error
 *   while the backend reports the analysis is still running)
 */
export function useAnalysisStream(analysisId, isRunning, getAccessToken, reconnectNonce = 0) {
  const [{ events, streamStatus, tokenUsage }, dispatch] = useReducer(streamReducer, initialStreamState);
  const esRef = useRef(null);

  useEffect(() => {
    if (!analysisId || !isRunning) {
      return;
    }

    let cancelled = false;
    dispatch({ type: 'RESET' });

    (async () => {
      const token = await getAccessToken();
      if (!token || cancelled) return;

      const url = `${config.apiUrl}/api/analyses/${analysisId}/stream?token=${encodeURIComponent(token)}`;
      const es = new EventSource(url);
      esRef.current = es;

      es.onmessage = (e) => {
        try {
          const event = JSON.parse(e.data);
          const entry = { ...event, timestamp: new Date().toISOString() };
          dispatch({ type: 'EVENT', payload: entry });

          if (event.type === 'complete' || event.type === 'error' || event.type === 'cancelled') {
            es.close();
            if (event.type === 'complete') dispatch({ type: 'COMPLETE' });
            else if (event.type === 'cancelled') dispatch({ type: 'CANCELLED' });
            else dispatch({ type: 'ERROR' });
          }
        } catch {
          // ignore unparseable frames
        }
      };

      es.onerror = () => {
        dispatch({ type: 'ERROR' });
        es.close();
      };
    })();

    return () => {
      cancelled = true;
      esRef.current?.close();
      esRef.current = null;
    };
  }, [analysisId, isRunning, getAccessToken, reconnectNonce]);

  return { events, streamStatus, tokenUsage };
}
