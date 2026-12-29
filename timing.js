// Waiting times of the page that are not about speech. Each number says where it comes from (see docs/WAIT_TIMES.md).

// After a dropped call the page tries to get back by itself. Start quickly (a short blip is usually over in a second), double the wait
// after every failure and stop doubling at 30 s: the usual advice for reconnecting (websocket.org guide, AWS "exponential backoff"
// article). It keeps trying about as long as the server keeps the person's seat (REJOIN_SECS = 180 s in conversation.py): 1+2+4+8+16
// and then 30 s five times = 181 s. No random jitter: that only helps when thousands of clients reconnect at once, and this server
// accepts at most MAX_SESSIONS (3) calls.
export const MAX_RETRIES = 10;
export const RETRY_CAP_MS = 30000;
export const retryDelayMs = (attempt) => Math.min(RETRY_CAP_MS, 1000 * 2 ** Math.max(0, attempt - 1));
