// Browsers slow a hidden page's own timers to as little as one a minute, but not a worker's.
setInterval(() => postMessage(null), 1_000);
