#!/usr/bin/env python3
"""CRM ovoz 3d: ovozni MediaRecorder o'rniga to'g'ridan-to'g'ri (PCM) yozib oladi. Ilova (Android WebView) ichida
MediaRecorder formati (3gp/amr) tanilmay qolishi mumkin edi - endi har qanday brauzer va ilovada bir xil ishlaydi.
Faqat index.html o'zgaradi. Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -
"""
import os, shutil, sys, time

IP = os.path.join(os.environ.get('GILAM_DIR', os.environ.get('CRM_DIR', '/opt/gilam-crm')), 'index.html')

NEW = r'''/*voice-v3d*/function recordServer(btn,onText,mode){
  navigator.mediaDevices.getUserMedia({audio:true}).then(function(stream){
    var AC=window.AudioContext||window.webkitAudioContext,ac=new AC(),sr=ac.sampleRate,src=ac.createMediaStreamSource(stream),pr=ac.createScriptProcessor(4096,1,1),mute=ac.createGain(),
        bufs=[],fin=false,spoke=false,quiet=0,t0=Date.now();
    mute.gain.value=0;try{ac.resume()}catch(e){}
    rec={stop:function(){finish()}};cur=btn;btn.classList.add('vm-on');
    barShow('\uD83C\uDFA4 Eshitaman [server]… gapiring');
    function finish(){
      if(fin)return;fin=true;
      try{pr.disconnect();src.disconnect();mute.disconnect()}catch(e){}
      stream.getTracks().forEach(function(t){t.stop()});try{ac.close()}catch(e){}
      var was=cur===btn;done();if(!was)return;
      if(!spoke){barShow('Ovoz eshitilmadi. Qayta bosing.',3500);return}
      barShow('Taniyapman…');
      try{
        var n=0,i,j;for(i=0;i<bufs.length;i++)n+=bufs[i].length;
        var all=new Float32Array(n),o=0;for(i=0;i<bufs.length;i++){all.set(bufs[i],o);o+=bufs[i].length}
        var ratio=sr/16000,len=Math.max(1,Math.floor(n/ratio)),b=new ArrayBuffer(44+len*2),v=new DataView(b);
        function w(p,t){for(var k=0;k<t.length;k++)v.setUint8(p+k,t.charCodeAt(k))}
        w(0,'RIFF');v.setUint32(4,36+len*2,true);w(8,'WAVE');w(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,16000,true);v.setUint32(28,32000,true);v.setUint16(32,2,true);v.setUint16(34,16,true);w(36,'data');v.setUint32(40,len*2,true);
        for(i=0;i<len;i++){var a=Math.floor(i*ratio),e2=Math.min(n,Math.floor((i+1)*ratio)),s=0,c=0;for(j=a;j<e2;j++){s+=all[j];c++}
          var x=c?s/c:0;x=Math.max(-1,Math.min(1,x));v.setInt16(44+i*2,x<0?x*0x8000:x*0x7FFF,true)}
        var u=new Uint8Array(b),bin='',CH=0x8000;for(j=0;j<u.length;j+=CH)bin+=String.fromCharCode.apply(null,u.subarray(j,j+CH));
        var b64=btoa(bin);
      }catch(er){barShow('Ovoz yozishda xato [server]: '+((er&&er.message)||er),9000);return}
      put('/api/app/voice',{audio:b64,mode:mode||'text'}).then(function(d){
          if(d.error==='off'){srv=false;barHide();return}
          if(d.error){barShow('Taniy olmadim [server] ('+d.error+(d.code?' '+d.code:'')+(d.model?' '+d.model:'')+')',9000);return}
          var t=(d.text||'').trim();if(!t&&!(d.order&&(d.order.name||d.order.phone||d.order.address))){barShow('Ovoz tanilmadi. Qayta bosing va aniqroq gapiring.',4000);return}
          barShow('\u2705 '+t,2500);onText(t,true,d.order)})
        .catch(function(er){barShow('Ovoz xatosi [server]: '+((er&&er.message)||er),9000)})}
    pr.onaudioprocess=function(e){if(fin)return;var d=e.inputBuffer.getChannelData(0),c=new Float32Array(d),m=0;bufs.push(c);
      for(var i=0;i<c.length;i++){var a=Math.abs(c[i]);if(a>m)m=a}
      if(m>0.05){spoke=true;quiet=0}else if(spoke)quiet+=c.length/sr*1000;
      var el=Date.now()-t0;if((spoke&&quiet>=1500)||el>25000||(!spoke&&el>9000))finish()};
    src.connect(pr);pr.connect(mute);mute.connect(ac.destination)
  }).catch(function(e){done();barShow('Mikrofonga ruxsat bering (brauzer sozlamasi).',4500)})}
'''

def main():
    h = open(IP, encoding='utf-8', newline='').read()
    if 'voice-v3d' in h:
        sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
    a = h.find('function recordServer(btn,onText,mode){')
    b = h.find('/* --- brauzer ovozi (zaxira) --- */')
    if a < 0 or b < a or h.count('function recordServer(') != 1:
        sys.exit("Mos kelmadi (avval install-voice3 bajarilsin) - hech narsa o'zgarmadi.")
    shutil.copy2(IP, IP + '.bak-v3d-' + time.strftime('%Y%m%d%H%M%S'))
    open(IP, 'w', encoding='utf-8', newline='').write(h[:a] + NEW + h[b:])
    print("Tayyor. Ilovani yoping, keshni tozalang va qayta oching; 🎤 ni bosing. Panelda [server] chiqishi kerak.")

main()
