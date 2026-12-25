/**
 * Tells the app when the backend turned the stored sign-in down (401 invalid_token), for example
 * because the 30-day token expired. The auth store listens and signs the person out, so the app
 * stops sending the dead token and asks them to sign in the next time an action needs it.
 */
type Listener = () => void;

const listeners = new Set<Listener>();

export function onTokenRejected(fn: Listener): () => void {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
}

export function tokenRejected(): void {
  for (const fn of [...listeners]) fn();
}
