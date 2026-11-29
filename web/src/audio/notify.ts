/**
 * Browser Notification helpers (WEB-4). Permission is requested on Find helpline / Call, never in
 * the same gesture as the mic tap (a permission prompt there makes speech recognition fail).
 */

let asked = false;

export function requestNotificationPermission(): void {
  if (asked) return;
  asked = true;
  try {
    if (typeof Notification !== 'undefined' && Notification.permission === 'default') {
      const r = Notification.requestPermission();
      if (r && typeof r.catch === 'function') r.catch(() => undefined);
    }
  } catch {
    /* some browsers throw outside a gesture; the on-page banner still shows */
  }
}

export function notifyAuthWall(): void {
  try {
    if (typeof Notification === 'undefined' || Notification.permission !== 'granted') return;
    const n = new Notification('The helpline is asking for your OTP', {
      body: 'Only you can enter it. Open Helpline Hold Agent and use the keypad.',
      tag: 'hha-auth-wall',
      requireInteraction: true,
    });
    n.onclick = () => {
      window.focus();
      n.close();
    };
  } catch {
    /* ignore */
  }
}
