export function downloadCsv(filename:string, headers:string[], rows:(string|number|null|undefined)[][]){
  const escape=(value:unknown)=>`"${String(value??'').replaceAll('"','""')}"`;
  const csv='\ufeff'+[headers,...rows].map(row=>row.map(escape).join(';')).join('\r\n');
  const blob=new Blob([csv],{type:'text/csv;charset=utf-8;'});
  const url=URL.createObjectURL(blob);
  const link=document.createElement('a');
  link.href=url; link.download=filename; document.body.appendChild(link); link.click(); link.remove();
  URL.revokeObjectURL(url);
}

export async function downloadApiPdf(path:string, filename:string){
  const {default:api}=await import('./api');
  const response=await api.get(path,{responseType:'blob'});
  const blob=response.data instanceof Blob?response.data:new Blob([response.data],{type:'application/pdf'});
  const url=URL.createObjectURL(blob);
  const link=document.createElement('a');
  link.href=url;
  link.download=filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(()=>URL.revokeObjectURL(url),1500);
}

export async function printApiPdf(path:string, title='Facture'){
  const printWindow=window.open('','_blank');
  if(!printWindow)throw new Error('Le navigateur a bloqué la fenêtre d’impression. Autorisez les fenêtres contextuelles pour SmartBiz.');
  printWindow.opener=null;
  printWindow.document.title=title;
  printWindow.document.body.innerHTML='<p style="font-family:Arial,sans-serif;padding:24px">Préparation de la facture…</p>';
  try{
    const {default:api}=await import('./api');
    const response=await api.get(path,{responseType:'blob'});
    const blob=response.data instanceof Blob?response.data:new Blob([response.data],{type:'application/pdf'});
    const url=URL.createObjectURL(blob);
    printWindow.location.replace(url);
    window.setTimeout(()=>URL.revokeObjectURL(url),120000);
  }catch(error){
    printWindow.close();
    throw error;
  }
}
