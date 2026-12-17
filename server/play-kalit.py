#!/usr/bin/env python3
"""Play Market uchun YUKLASH KALITINI yaratadi. Parolni faqat siz yozasiz, u hech qayerga yuborilmaydi.
Natija: /root/play-kalit/ papkasida upload.jks (saqlab qo'ying!) va kalit-b64.txt (GitHub sirriga qo'yiladi)."""
import base64, getpass, os, shutil, subprocess, sys

d = '/root/play-kalit'
if not shutil.which('keytool'):
    print("Java topilmadi. Avval o'rnating:  apt-get install -y default-jre-headless  (keyin shu buyruqni qayta bajaring)")
    sys.exit(1)
os.makedirs(d, exist_ok=True)
jks = d + '/upload.jks'
if os.path.exists(jks):
    print('Kalit allaqachon bor:', jks, "- ustidan yozmayman. Kerak bo'lsa papkani o'zingiz o'chiring.")
    sys.exit(1)
p1 = getpass.getpass('Yangi kalit paroli (kamida 8 belgi, yozilganda ko\'rinmaydi): ')
if len(p1) < 8 or p1 != getpass.getpass('Parolni qayta yozing: '):
    print('Parol qisqa yoki mos kelmadi.')
    sys.exit(1)
r = subprocess.run(['keytool', '-genkeypair', '-keystore', jks, '-storetype', 'PKCS12', '-alias', 'upload', '-keyalg', 'RSA',
                    '-keysize', '2048', '-validity', '10000', '-storepass', p1, '-keypass', p1,
                    '-dname', 'CN=Toza Gilam, O=Toza Gilam, C=UZ'], capture_output=True, text=True)
if r.returncode:
    print(r.stdout, r.stderr)
    sys.exit(1)
os.chmod(jks, 0o600)
open(d + '/kalit-b64.txt', 'w').write(base64.b64encode(open(jks, 'rb').read()).decode())
os.chmod(d + '/kalit-b64.txt', 0o600)
print('''Tayyor.
1) %s faylini va parolni xavfsiz joyga saqlang (yo'qolsa Play'da yangi kalit so'rash kerak bo'ladi).
2) GitHub -> repo -> Settings -> Secrets and variables -> Actions -> New repository secret:
   UPLOAD_KEYSTORE_B64  = %s/kalit-b64.txt ichidagi matn (cat %s/kalit-b64.txt)
   UPLOAD_STORE_PASSWORD = yozgan parolingiz
3) Keyin menga "kalit qo'shdim" deb yozing.''' % (jks, d, d))
