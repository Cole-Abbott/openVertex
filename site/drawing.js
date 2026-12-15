// Local dimensioned drawing. All planar geometry is in millimeters.
(() => {
  const byId = id => document.getElementById(id);
  const bore = byId('bore');
  const ink = '#334258';
  const blue = '#174ff4';
  const slots = [[-40,-17], [-40,17], [40,-17], [40,17]];
  const sx = 3.38, sy = 1.89, rx = Math.SQRT2*sx, ry = Math.SQRT2*sy;
  const z = Math.sqrt(rx*rx - ry*ry);
  const center = 209;
  let sketch = false;

  function planar(content, y = center) {
    const matrix = sketch ? 'matrix(4.55 0 0 4.55 320 210)' : `matrix(${sx} ${sy} ${-sx} ${sy} 320 ${y})`;
    return `<g transform="${matrix}">${content}</g>`;
  }
  function plate(inset, fill, stroke = ink) {
    return `<rect x="${inset-52}" y="${inset-37}" width="${104-2*inset}" height="${74-2*inset}" rx="${10-inset}" stroke="${stroke}" stroke-width=".24" fill="${fill}"/>`;
  }
  function slot(x, y, pad, fill, stroke = ink) {
    return `<rect x="${x-4-pad}" y="${y-11-pad}" width="${8+2*pad}" height="${22+2*pad}" rx="${4+pad}" stroke="${stroke}" stroke-width=".22" fill="${fill}"/>`;
  }
  function ring(y, radius, fill, stroke = ink) {
    return `<ellipse cx="320" cy="${y}" rx="${rx*radius}" ry="${ry*radius}" fill="${fill}" stroke="${stroke}"/>`;
  }
  function cylinder(y, radius, height) {
    const x = rx*radius, h = ry*radius;
    return `<path d="M${320-x} ${y}v${height}a${x} ${h} 0 0 0 ${2*x} 0v-${height}" fill="url(#turn)" stroke="${ink}"/>` +
      ring(y, radius, 'url(#face)');
  }
  function dimensions(lines, labels) {
    return `<g fill="none" stroke="${blue}" stroke-width="1.3">${lines}</g>
      <g font-family="Menlo,Consolas,monospace" font-size="17" fill="${blue}">${labels}</g>`;
  }
  function solid(r) {
    const bottom = center + 8*z;
    // Clip the projected side walls between the upper and lower rounded edges.
    const x = (89 - 20 + Math.SQRT2*10)*sx;
    const left = center - 15*sy, right = center + 15*sy;
    let svg = `<g filter="url(#shadow)" opacity=".25">${planar(plate(0,'#566980','none'),bottom+11)}</g>`;
    svg += planar(plate(0,'url(#wall)'), bottom);
    svg += `<path d="M${320-x} ${left}l${2*x} ${right-left}v${8*z}l${-2*x} ${left-right}Z" fill="url(#wall)"/>
      <path d="M${320-x} ${left}v${8*z}M${320+x} ${right}v${8*z}" stroke="${ink}"/>`;
    svg += planar(plate(0,'#bac5d4'),center+2);
    svg += planar(plate(.6,'url(#face)'));
    for (const [i,[u,v]] of slots.entries()) {
      const cut = slot(u,v,0,'white','none');
      svg += planar(slot(u,v,.4,'#c1cad8')+slot(u,v,0,'url(#inside)'));
      svg += `<clipPath id="cut${i}">${planar(cut)}</clipPath><g clip-path="url(#cut${i})">${planar(slot(u,v,0,'white'),bottom)}</g>`;
    }
    const top = center-20*z;
    svg += `<g filter="url(#shadow)" opacity=".25">${ring(center+6,30,'#23364a','none')}</g>`;
    svg += cylinder(center-5*z,29,5*z);
    svg += cylinder(center-6*z,28,z);
    svg += cylinder(top+4,23,14*z-4);
    svg += cylinder(top,22,4);
    svg += ring(top,r+1,'#c0cede')+ring(top+3,r,'url(#inside)');
    svg += `<clipPath id="insideBore">${ring(top+3,r,'white','none')}</clipPath>
      <g clip-path="url(#insideBore)">${ring(bottom,r,'white')}</g>`;
    const bx = 320+rx*r*.74, by = top+3-ry*r*.673;
    const dx = 320-89*sx-30, dy = bottom-15*sy+17;
    svg += dimensions(`
      <path d="M526 37H462L${bx} ${by}" marker-end="url(#tip)"/>
      <path d="M18 79H83L${320-64*sx} ${center-16*sy}" marker-end="url(#tip)"/>
      <path d="M${dx+56} ${dy-31}l-66 37M${dx+104*sx+56} ${dy+104*sy-31}l-66 37" stroke-width=".9"/>
      <path d="M${dx} ${dy}l${104*sx} ${104*sy}" marker-start="url(#tip)" marker-end="url(#tip)"/>`,
      `<text x="468" y="29">Ø${r*2}</text><text x="18" y="69">4× 8 × 22</text>
      <text transform="translate(${dx+52*sx} ${dy+52*sy}) rotate(29.2)" text-anchor="middle" y="22">104</text>`);
    return svg;
  }

  function plan(r) {
    let drawing = plate(0,'#eef4ff')+slots.map(([x,y])=>slot(x,y,0,'white')).join('');
    drawing += `<circle r="${r}" fill="white" stroke="${ink}" stroke-width=".27"/>
      <g fill="none" stroke="#73869f" stroke-width=".22" stroke-dasharray="3 1 .5 1">
        <circle r="29"/><circle r="23"/><path d="M-56 0H56M0-41V41"/>
        ${slots.map(([x,y])=>`<path d="M${x} ${y-13}v26M${x-6} ${y-7}h12M${x-6} ${y+7}h12"/>`).join('')}
      </g>`;
    return planar(drawing)+dimensions(`
      <path d="M83 347V420M557 347V420M110 42H37M110 378H37"/>
      <path d="M83 409H557" marker-start="url(#tip)" marker-end="url(#tip)"/>
      <path d="M47 42V378" marker-start="url(#tip)" marker-end="url(#tip)"/>
      <path d="M467 81H426L${320+2.9*r} ${210-3.506*r}" marker-end="url(#tip)"/>`,
      `<text x="305" y="402">104</text><text transform="translate(39 220) rotate(-90)">74</text>
       <text x="430" y="73">Ø${2*r}</text>`);
  }

  function draw() {
    const diameter = Number(bore.value);
    document.querySelector('output').textContent = diameter+' mm';
    byId('model').innerHTML = sketch ? plan(diameter/2) : solid(diameter/2);
    byId('drawing').setAttribute('aria-label',
      (sketch ? 'Plan view' : 'Isometric view')+' of a 104 by 74 mm bearing mount with four slots and a '+diameter+' mm bore');
    byId('sketch').setAttribute('aria-pressed', String(sketch));
    byId('solid').setAttribute('aria-pressed', String(!sketch));
  }
  bore.oninput = draw;
  byId('sketch').onclick = () => { sketch=true; draw(); };
  byId('solid').onclick = () => { sketch=false; draw(); };
  byId('reset').onclick = () => { bore.value = 28; draw(); };
  draw();
})();
