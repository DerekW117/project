export async function api<T>(path:string,method="GET",body?:unknown):Promise<T>{
  const r=await fetch("/api/"+path,{method,cache:"no-store",headers:{"Content-Type":"application/json","X-Sidera-Request":"settings"},body:body===undefined?undefined:JSON.stringify(body)});
  const data=await r.json();
  if(!r.ok) throw Error(typeof data.detail==="string"?data.detail:"请求失败，请检查输入");
  return data as T;
}
export function message(e:unknown){return e instanceof Error?e.message:"请求失败";}
