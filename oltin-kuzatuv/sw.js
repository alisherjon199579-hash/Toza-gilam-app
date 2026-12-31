self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(clients.claim()));
self.addEventListener('push', e => {
  const m = e.data ? e.data.json() : {title: 'Oltin Kuzatuv', body: ''};
  e.waitUntil(self.registration.showNotification(m.title, {body: m.body, icon: 'icon.png', badge: 'icon.png',
    vibrate: [300, 150, 300, 150, 300], requireInteraction: true, tag: m.tag, renotify: !!m.tag}));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil(clients.matchAll({type: 'window'}).then(w => w.length ? w[0].focus() : clients.openWindow('./')));
});
