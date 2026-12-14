const $ = id => document.getElementById(id);
const repo = 'https://github.com/Cole-Abbott/openVertex';
const tabs = [...document.querySelectorAll('[data-key]')];
tabs.forEach(tab => tab.addEventListener('click', () => {
  tabs.forEach(el => el.setAttribute('aria-pressed',String(el===tab)));
  $('prompt').textContent = 'Help me set up openVertex for Onshape using '+tab.textContent+
    ' on macOS. Follow '+repo+'/blob/main/AGENTS.md and guide me through each screen. Keep credentials out of chat.';
  $('status').textContent='';
}));
$('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText($('prompt').textContent);
    $('status').textContent='Copied ✓';
  } catch {
    const range=document.createRange();
    range.selectNodeContents($('prompt'));
    window.getSelection().removeAllRanges();
    window.getSelection().addRange(range);
    $('status').textContent='Press ⌘C';
  }
};
function tools(){
  const query=$('search').value.toLowerCase().trim().replaceAll(' ','_');
  const list=$('list');
  list.replaceChildren();
  for(const [category, names] of Object.entries(catalog)){
    const matches=names.filter(n=>n.includes(query)||category.toLowerCase().replaceAll(' ','_').includes(query));
    if(!matches.length) continue;
    const group=document.createElement('details'),summary=document.createElement('summary'),block=document.createElement('div');
    block.className='tools';
    group.open=!!query;
    summary.textContent=category;
    const count=document.createElement('span');
    count.textContent=matches.length;
    summary.append(count);
    for(const n of matches){
      const a=document.createElement('a');
      a.href=repo+'/blob/main/docs/tools.md#tool-'+n;
      a.textContent=n;
      block.append(a);
    }
    group.append(summary,block);
    list.append(group);
  }
  if(!list.children.length)list.textContent='No matching tools. Try sketch, native or assembly.';
}
$('search').oninput=tools;
tools();

// Axonometric illustration. Every diameter uses the same screen scale.
function draw(){
  const bore=Number($('bore').value),r=bore*2.23;
  document.querySelector('output').textContent=bore+' mm';
  const ellipse=(x,y,r,fill,stroke='#153f39')=>
    `<ellipse cx="${x}" cy="${y}" rx="${r}" ry="${.577*r}" fill="${fill}" stroke="${stroke}"/>`;
  const plate=(h,fill,stroke)=>`<rect x="-40" y="-28" width="80" height="56" rx="8" transform="matrix(3.15 1.82 -3.15 1.82 285 ${h})" fill="${fill}" stroke="${stroke}" stroke-width=".3"/>`;
  const hole=(x,y,r,d,id)=>`<clipPath id="clip${id}">${ellipse(x,y,r,'white')}</clipPath>
      ${ellipse(x,y,r,'url(#inside)')}<g clip-path="url(#clip${id})">${ellipse(x,y+d,r,'#102f2a')}</g>
      ${ellipse(x,y,r,'none','#32594d')}`;
  const bolt=(u,v)=>hole(285+(u-v)*3.15,184+(u+v)*1.82,18,25,u+'_'+v);
  let svg=plate(227,'#071e1b77','none');
  for(let i=31;i>0;i--)svg+=plate(184+i,'url(#metal)',i===31?'#052623':'none');
  svg+=plate(184,'url(#face)','#eaffe9')+bolt(-31,-19)+bolt(31,-19)+bolt(-31,19);
  svg+=ellipse(285,184,99,'#436a6133','none');
  svg+='<path d="M191 109v75a94 54 0 0 0 188 0v-75" stroke="#32594d" fill="url(#metal)"/>';
  svg+=ellipse(285,109,94,'url(#face)','#ecfff6')+hole(285,109,r,101,'bore')+bolt(31,19);
  svg+=`<g stroke="#cdf882" stroke-width="1.2" fill="none">
      <path d="M${285+r*.707} ${109-r*.408}L420 41h73M119 158L72 134H23"/>
      <circle cx="${285+r*.707}" cy="${109-r*.408}" r="3" fill="#cdf882"/>
      <circle cx="119" cy="158" r="3" fill="#cdf882"/>
      <path d="M76 163l-37 21m273 113l-37 21M51 177l236 136" stroke-opacity=".8"/>
      <path d="M47 182l8-11M283 318l8-11"/>
    </g><g fill="#d7ffa1" font-size="15" font-family="Menlo,monospace">
    <text x="422" y="33">Ø${bore} mm</text><text x="23" y="125">4× Ø8</text>
    <text transform="translate(139 245) rotate(30)" dy="14">80 mm</text></g>`;
  $('model').innerHTML=svg;
  $('drawing').setAttribute('aria-label','Example bearing mount with four 8 mm holes and a '+bore+' mm bore');
}
$('bore').oninput=draw;
$('reset').onclick=()=>{$('bore').value=28;draw();};
draw();
