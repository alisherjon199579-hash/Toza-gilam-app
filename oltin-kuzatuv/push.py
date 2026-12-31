"""Web Push (RFC 8291 + VAPID). Kerak: python3-cryptography."""
import base64, json, os, struct, time, urllib.error, urllib.parse, urllib.request
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

HOSTS = ('fcm.googleapis.com', 'updates.push.services.mozilla.com', 'web.push.apple.com', '.notify.windows.com')
b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b'=').decode()
unb64 = lambda s: base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))
point = lambda k: k.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
hkdf = lambda salt, ikm, info, n: HKDF(algorithm=hashes.SHA256(), length=n, salt=salt, info=info).derive(ikm)

class Push:
    def __init__(self, folder):
        self.keyfile = os.path.join(folder, 'vapid.pem')
        self.subfile = os.path.join(folder, 'subs.json')
        try:
            self.key = serialization.load_pem_private_key(open(self.keyfile, 'rb').read(), None)
        except FileNotFoundError:
            self.key = ec.generate_private_key(ec.SECP256R1())
            pem = self.key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
            with os.fdopen(os.open(self.keyfile, os.O_WRONLY | os.O_CREAT, 0o600), 'wb') as f:
                f.write(pem)
        self.public = b64(point(self.key.public_key()))
        try:
            self.subs = json.load(open(self.subfile))
        except (OSError, ValueError):
            self.subs = {}

    def save(self):
        with open(self.subfile + '.tmp', 'w') as f:
            json.dump(self.subs, f)
        os.replace(self.subfile + '.tmp', self.subfile)

    def add(self, sub):
        """Faqat haqiqiy push xizmatlari manzili qabul qilinadi (ko'pi bilan 10 qurilma)."""
        url = urllib.parse.urlparse(sub['endpoint'])
        host = url.hostname or ''
        if url.scheme != 'https' or url.port or not any(host.endswith(h) if h[0] == '.' else host == h for h in HOSTS):
            raise ValueError('manzil')
        keys = {k: sub['keys'][k] for k in ('p256dh', 'auth')}
        if len(unb64(keys['p256dh'])) != 65 or len(unb64(keys['auth'])) != 16:
            raise ValueError('kalit')
        if sub['endpoint'] not in self.subs and len(self.subs) >= 10:
            self.subs.pop(next(iter(self.subs)))
        self.subs[sub['endpoint']] = keys
        self.save()

    def encrypt(self, keys, data):
        ua = unb64(keys['p256dh'])
        eph = ec.generate_private_key(ec.SECP256R1())
        server = point(eph.public_key())
        shared = eph.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua))
        ikm = hkdf(unb64(keys['auth']), shared, b'WebPush: info\0' + ua + server, 32)
        salt = os.urandom(16)
        cek = hkdf(salt, ikm, b'Content-Encoding: aes128gcm\0', 16)
        nonce = hkdf(salt, ikm, b'Content-Encoding: nonce\0', 12)
        return salt + struct.pack('!IB', 4096, len(server)) + server + AESGCM(cek).encrypt(nonce, data + b'\x02', None)

    def vapid(self, endpoint):
        u = urllib.parse.urlparse(endpoint)
        head = b64(json.dumps({'typ': 'JWT', 'alg': 'ES256'}).encode())
        body = b64(json.dumps({'aud': f'{u.scheme}://{u.netloc}', 'exp': int(time.time()) + 12 * 3600,
                               'sub': 'mailto:admin@toza-gilam.uz'}).encode())
        r, s = utils.decode_dss_signature(self.key.sign(f'{head}.{body}'.encode(), ec.ECDSA(hashes.SHA256())))
        return f'vapid t={head}.{body}.{b64(r.to_bytes(32, "big") + s.to_bytes(32, "big"))}, k={self.public}'

    def send(self, endpoint, message):
        req = urllib.request.Request(endpoint, self.encrypt(self.subs[endpoint], json.dumps(message).encode()), {
            'Authorization': self.vapid(endpoint), 'Content-Encoding': 'aes128gcm',
            'Content-Type': 'application/octet-stream', 'TTL': '900', 'Urgency': 'high'})
        try:
            urllib.request.urlopen(req, timeout=20).read()
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                self.subs.pop(endpoint, None)
                self.save()
            raise

    def broadcast(self, message):
        sent, errors = 0, []
        for endpoint in list(self.subs):
            try:
                self.send(endpoint, message)
                sent += 1
            except Exception as e:
                errors.append(str(e)[:100])
        return sent, errors
