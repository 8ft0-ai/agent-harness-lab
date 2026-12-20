// Shared fail-closed session policy. Size guards protect the runner and context.
export const BREAKERS=Object.freeze({
  requests:30, outputPerRequest:32768, outputReserved:30*32768,
  requestBytes:524288, tools:300, elapsedMs:1800000, requestTimeoutMs:300000
});

export function repetitionGuard(){
  let last, count=0;
  return (name,args)=>{
    // The only tools are read and verify_candidate, both with flat arguments.
    const key=JSON.stringify([name,Object.entries(args??{}).sort(([a],[b])=>a.localeCompare(b))]);
    count=last===key?count+1:1;
    last=key;
    return count>=3;
  };
}
