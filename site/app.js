const $ = id => document.getElementById(id);
const repo = 'https://github.com/Cole-Abbott/openVertex';
$('total').textContent = Object.values(catalog).flat().length;
const tabs = [...document.querySelectorAll('[data-key]')];
function renderPrompt(tab, updating) {
  tabs.forEach(el => el.setAttribute('aria-pressed',String(el===tab)));
  $('install').setAttribute('aria-pressed',String(!updating));
  $('update').setAttribute('aria-pressed',String(updating));
  $('setup-info').hidden=updating;
  $('update-info').hidden=!updating;
  $('prompt').textContent = updating
    ? 'Update openVertex for Onshape using '+tab.textContent+' on my computer. Follow '+repo+'/blob/main/docs/updates.md and preserve my existing settings and access. Keep credentials out of chat.'
    : 'Help me set up openVertex for Onshape using '+tab.textContent+
      ' on my computer. Follow '+repo+'/blob/main/AGENTS.md and guide me through each screen. Keep credentials out of chat.';
  $('status').textContent='';
}
const selectedTab=()=>tabs.find(el=>el.getAttribute('aria-pressed')==='true');
tabs.forEach(tab=>tab.onclick=()=>renderPrompt(tab,$('update').getAttribute('aria-pressed')==='true'));
function chooseMode(updating){
  renderPrompt(selectedTab(),updating);
  history.replaceState(null,'',updating?'#update':'#setup');
}
$('install').onclick=()=>chooseMode(false);
$('update').onclick=()=>chooseMode(true);
window.addEventListener('hashchange',()=>renderPrompt(selectedTab(),location.hash==='#update'));
renderPrompt(selectedTab(),location.hash==='#update');
$('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText($('prompt').textContent);
    $('status').textContent='Copied ✓';
  } catch {
    const range=document.createRange();
    range.selectNodeContents($('prompt'));
    window.getSelection().removeAllRanges();
    window.getSelection().addRange(range);
    $('status').textContent=/Mac|iPhone|iPad/.test(navigator.platform) ? 'Press ⌘C' : 'Copy the selected text';
  }
};
// Match modeling terms even when the MCP tool has a broader name.
const keywords = {
  add_drawing_gdt: 'gd&t gdt geometric tolerancing datum symbols feature_control_frame',
  create_drawing: 'drafting sheets templates orthographic',
  add_drawing_views: 'projected section detail auxiliary scale',
  dimension_drawing: 'dimensions linear radial associative',
  annotate_drawing: 'notes hole callouts',
  export_drawing: 'pdf dwg dxf',
  create_sketch: 'slots tangent arcs profiles radii',
  get_settings: 'preferences units',
  studio_audit: 'solver checks constraints well_defined',
  usage_report: 'task requests quota budget',
  prepare_native: 'rib sheet_metal plane',
  prepare_hole: 'drill fasteners',
};
function tools(){
  const query=$('search').value.toLowerCase().trim().replaceAll(' ','_');
  const list=$('list');
  list.replaceChildren();
  for(const [category, names] of Object.entries(catalog)){
    const groupName = category.toLowerCase().replaceAll(' ', '_');
    const matches = names.filter(name =>
      name.includes(query) || groupName.includes(query) || keywords[name]?.includes(query)
    );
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
