// Decode the browser's native recording and render a mono 16 kHz PCM WAV locally.
export async function wav(blob:Blob){
 const context=new AudioContext();
 let source:AudioBuffer;
 try{source=await context.decodeAudioData(await blob.arrayBuffer())}finally{await context.close()}
 const renderer=new OfflineAudioContext(1,Math.ceil(source.duration*16000),16000);
 const player=renderer.createBufferSource();player.buffer=source;player.connect(renderer.destination);player.start();
 const samples=(await renderer.startRendering()).getChannelData(0);
 const bytes=new ArrayBuffer(44+samples.length*2),view=new DataView(bytes);
 const tag=(offset:number,s:string)=>[...s].forEach((c,i)=>view.setUint8(offset+i,c.charCodeAt(0)));
 tag(0,"RIFF");view.setUint32(4,bytes.byteLength-8,true);tag(8,"WAVE");tag(12,"fmt ");
 view.setUint32(16,16,true);view.setUint16(20,1,true);view.setUint16(22,1,true);
 view.setUint32(24,16000,true);view.setUint32(28,32000,true);view.setUint16(32,2,true);
 view.setUint16(34,16,true);tag(36,"data");view.setUint32(40,samples.length*2,true);
 samples.forEach((v,i)=>view.setInt16(44+i*2,Math.max(-1,Math.min(1,v))*(v<0?32768:32767),true));
 return bytes;
}
