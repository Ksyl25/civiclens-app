'use strict';
const $ = id => document.getElementById(id);
const statuses = {nouveau: 'Nouveau', en_cours: 'En cours', resolu: 'Résolu'};
const severities = {faible: 'Faible', moderee: 'Modérée', elevee: 'Élevée', non_evaluee: 'Non évaluée'};
let token = '', preview, trackedPhoto, poll, edited = false;
let map, markers, choosing = false, selected, data = {incidents: [], demo: []};

function node(tag, value = '', className = '') {
  const element = document.createElement(tag);
  element.textContent = value;
  if (className) element.className = className;
  return element;
}

function message(id, text, failure = false) {
  $(id).textContent = text;
  $(id).classList.toggle('error', failure);
}

async function request(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === 'string' ? body.detail : 'Le service ne répond pas. Réessaie dans un instant.');
  }
  return response.json();
}

function auth(json = false) {
  return {Authorization: 'Bearer ' + token, ...(json ? {'Content-Type': 'application/json'} : {})};
}

function selectPhoto() {
  if (preview) URL.revokeObjectURL(preview);
  preview = null;
  const file = $('photo').files[0];
  if (!file) {
    $('preview').hidden = true;
    $('preview-image').removeAttribute('src');
    $('upload-label').textContent = 'Choisir une photo';
    return;
  }
  if (file.size > 5 * 1024 * 1024 || !['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
    $('photo').value = '';
    selectPhoto();
    message('submit-message', 'Choisis une photo JPEG, PNG ou WebP de moins de 5 Mio.', true);
    return;
  }
  preview = URL.createObjectURL(file);
  $('preview-image').src = preview;
  $('preview').hidden = false;
  $('file-name').textContent = 'Photo ajoutée · ' + file.name;
  $('upload-label').textContent = 'Remplacer la photo';
  message('submit-message', '');
}

function setLocation(lat, lon) {
  $('latitude').value = lat.toFixed(4);
  $('longitude').value = lon.toFixed(4);
  $('remove-location').hidden = false;
  $('publish').disabled = false;
  message('position-message', 'Position ajoutée · ' + lat.toFixed(4) + ', ' + lon.toFixed(4));
}

function clearLocation() {
  $('latitude').value = $('longitude').value = '';
  $('publish').checked = false;
  $('publish').disabled = true;
  $('remove-location').hidden = true;
  message('position-message', 'La localisation est facultative.');
}

async function loadPhoto(active) {
  if (trackedPhoto) URL.revokeObjectURL(trackedPhoto);
  $('saved-photo').hidden = true;
  try {
    const response = await fetch('/api/incidents/current/photo', {headers: auth()});
    if (!response.ok) return;
    const photo = await response.blob();
    if (active !== token) return;
    trackedPhoto = URL.createObjectURL(photo);
    $('tracked-image').src = trackedPhoto;
    $('saved-photo').hidden = false;
  } catch {
    // The report remains accessible if its photo has expired.
  }
}

async function track() {
  const active = token;
  clearTimeout(poll);
  try {
    const report = await request('/api/incidents/current', {headers: auth()});
    if (token !== active) return;
    $('intervention').textContent = 'Statut de l’intervention · ' + statuses[report.status];
    if (report.analysis === 'pending') {
      $('analysis').textContent = 'Analyse en cours. Tu peux préciser le problème pendant l’attente.';
      poll = setTimeout(track, 5000);
    } else if (report.analysis === 'unavailable') {
      $('analysis').textContent = 'Analyse indisponible. Ton signalement est enregistré.';
    } else {
      $('analysis').textContent = report.ai_description || 'L’IA n’a pas produit de phrase pour cette photo.';
    }
    $('analysis').lang = report.analysis === 'done' && report.ai_description ? 'en' : 'fr';
    $('ai-tags').textContent = report.ai_tags ? 'Éléments détectés · ' + report.ai_tags : '';
    $('intervention-history').replaceChildren(...report.history.map(entry =>
      node('li', statuses[entry.status] + ' · ' + new Date(entry.at).toLocaleString('fr-FR'))
    ));
    if (!edited) {
      $('edit-description').value = report.description;
      $('edit-severity').value = report.severity;
      $('edit-public').checked = report.map_visible;
      $('edit-public').disabled = !report.can_publish;
    }
  } catch (error) {
    if (token === active) message('tracking-message', error.message, true);
  }
}

function openTrack(value, justSent) {
  token = value;
  edited = false;
  $('signaler').hidden = true;
  $('track').hidden = false;
  $('confirmation').hidden = !justSent;
  $('analysis').textContent = 'Chargement du signalement…';
  $('track').scrollIntoView();
  track();
  loadPhoto(value);
}

function details(point) {
  selected = point.id;
  const contents = [node('h3', 'Détails du signalement')];
  if (point.demo) contents.push(node('span', 'Exemple fictif', 'badge'));
  contents.push(node('p', statuses[point.status] + ' · Gravité ' + severities[point.severity].toLowerCase()));
  const image = node('img');
  image.alt = 'Photo du signalement';
  image.src = point.image;
  image.onerror = () => image.replaceWith(node('p', 'Photo indisponible.', 'muted'));
  contents.push(image);
  if (point.description) contents.push(node('p', point.description));
  if (point.ai_description) {
    const caption = node('p', point.ai_description, 'muted');
    caption.lang = 'en';
    contents.push(node('strong', 'Description de l’IA'), caption);
  }
  if (point.ai_tags) contents.push(node('p', 'Éléments détectés · ' + point.ai_tags, 'muted'));
  if (point.created_at) contents.push(node('p', 'Publié le ' + new Date(point.created_at).toLocaleDateString('fr-FR'), 'muted'));
  if (point.source) {
    const credit = node('a', point.credit);
    credit.href = point.source;
    const license = node('a', 'Licence de la photo');
    license.href = point.license;
    contents.push(credit, node('br'), license);
  }
  $('detail').replaceChildren(...contents);
}

function metric(value, label) {
  const item = node('div', '', 'metric');
  item.append(node('strong', value), node('span', label));
  return item;
}

function bars(target, rows, maximum) {
  target.replaceChildren(...rows.map(({label, count, onClick}) => {
    const row = node('div', '', 'bar-row');
    const title = node(onClick ? 'button' : 'span', label);
    if (onClick) title.addEventListener('click', onClick);
    const meter = node('meter');
    meter.max = Math.max(1, maximum);
    meter.value = count;
    meter.setAttribute('aria-label', label);
    row.append(title, meter, node('strong', count));
    return row;
  }));
}

function renderPoints() {
  const real = data.incidents;
  const demo = $('show-demo').checked ? data.demo : [];
  const shown = [...real, ...demo];
  if (selected && !shown.some(point => point.id === selected)) {
    selected = null;
    $('detail').replaceChildren(node('h3', 'Détails du signalement'), node('p', 'Sélectionne un point sur la carte.', 'muted'));
  }
  $('metrics').replaceChildren(
    metric(real.length, 'Signalements publics actifs'),
    metric(real.filter(point => point.status === 'en_cours').length, 'Pris en charge'),
    metric(real.filter(point => point.severity === 'elevee').length, 'Gravité élevée déclarée'),
    metric(demo.length, 'Exemples fictifs affichés')
  );
  bars($('severity-bars'), Object.entries(severities).map(([key, label]) => ({
    label, count: shown.filter(point => point.severity === key).length
  })), shown.length);
  const grid = new Map();
  for (const point of shown) {
    const lat = Math.floor(point.latitude * 100) / 100 + .005;
    const lon = Math.floor(point.longitude * 67) / 67 + .00746;
    const label = lat.toFixed(3) + '° N · ' + lon.toFixed(3) + '° E';
    const zone = grid.get(label) || {label, count: 0, onClick: () => map?.setView([lat, lon], 14)};
    zone.count++;
    grid.set(label, zone);
  }
  const zones = [...grid.values()].sort((a, b) => b.count - a.count).slice(0, 5);
  bars($('zone-bars'), zones, Math.max(0, ...zones.map(zone => zone.count)));
  if (!zones.length) $('zone-bars').append(node('p', 'Aucun point à regrouper.', 'muted'));
  renderMarkers(shown);
  $('point-list').replaceChildren(...shown.map(point => {
    const button = node('button', pointLabel(point).slice(0, 100), 'secondary');
    button.addEventListener('click', () => {
      details(point);
      map?.setView([point.latitude, point.longitude], 14);
      $('detail').scrollIntoView({block: 'nearest'});
    });
    return button;
  }));
  if (!choosing && map) {
    message('map-message', data.truncated ? 'Affichage limité aux 500 premiers signalements publics actifs.' :
      shown.length + ' point(s) affiché(s) dans la métropole.');
  }
}

function pointLabel(point) {
  return (point.demo ? 'Fictif · ' : '') +
    (point.description || point.ai_description || 'Signalement sans description');
}

function renderMarkers(points) {
  if (!markers) return;
  markers.clearLayers();
  const groups = [];
  for (const point of points) {
    const position = map.project([point.latitude, point.longitude], map.getZoom());
    const nearby = groups.find(group => group.position.distanceTo(position) < 27);
    if (nearby) nearby.points.push(point);
    else groups.push({position, points: [point]});
  }
  for (const group of groups) {
    const [first] = group.points;
    const count = group.points.length;
    const style = group.points.every(point => point.demo) ? 'demo' : 'real';
    const label = count === 1 ? pointLabel(first) : count + ' signalements proches';
    const icon = L.divIcon({
      className: 'pin ' + style,
      iconSize: count === 1 ? [19, 19] : [27, 27],
      html: count === 1 ? false : String(count)
    });
    L.marker([first.latitude, first.longitude], {icon, alt: label, title: label})
      .on('add', event => event.target.getElement()?.setAttribute('aria-label', label))
      .on('click', () => {
        if (choosing) {
          choosing = false;
          setLocation(first.latitude, first.longitude);
          renderPoints();
          $('signaler').scrollIntoView();
        } else if (count === 1) {
          details(first);
        } else {
          selected = null;
          const buttons = group.points.map(point => {
            const button = node('button', pointLabel(point), 'secondary');
            button.addEventListener('click', () => details(point));
            return button;
          });
          $('detail').replaceChildren(node('h3', label), ...buttons);
        }
      }).addTo(markers);
  }
}

async function loadPublicPoints() {
  try {
    data = await request('/api/map/incidents');
    renderPoints();
  } catch (error) {
    message('map-message', error.message, true);
  }
}

async function setupMap() {
  if (typeof L === 'undefined') {
    message('map-message', 'Carte indisponible. Les fiches restent consultables.', true);
    return;
  }
  map = L.map('map').setView([50.65, 3.09], 11);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
  }).addTo(map);
  markers = L.layerGroup().addTo(map);
  map.on('zoomend', () => renderMarkers([...data.incidents, ...($('show-demo').checked ? data.demo : [])]));
  map.on('click', event => {
    if (!choosing) return;
    choosing = false;
    setLocation(event.latlng.lat, event.latlng.lng);
    renderPoints();
    $('signaler').scrollIntoView();
  });
  try {
    const outline = await request('/assets/mel.geojson');
    const bounds = L.geoJSON(outline).getBounds();
    map.fitBounds(bounds, {padding: [12, 12]});
    map.setMaxBounds(bounds.pad(.15));
  } catch {
    map.setMaxBounds([[50.49, 2.8], [50.81, 3.32]]);
  }
}

$('photo').addEventListener('change', selectPhoto);
$('remove-photo').addEventListener('click', () => { $('photo').value = ''; selectPhoto(); });
$('remove-location').addEventListener('click', clearLocation);
$('report-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (!$('photo').files.length) {
    message('submit-message', 'Ajoute une photo avant l’envoi.', true);
    $('photo').focus();
    return;
  }
  $('submit-report').disabled = true;
  message('submit-message', 'Envoi de la photo…');
  try {
    const result = await request('/api/incidents', {method: 'POST', body: new FormData($('report-form'))});
    history.replaceState(null, '', '#suivi=' + result.tracking_token);
    $('report-form').reset();
    selectPhoto();
    clearLocation();
    message('submit-message', '');
    openTrack(result.tracking_token, true);
    loadPublicPoints();
  } catch (error) {
    message('submit-message', error.message, true);
  } finally {
    $('submit-report').disabled = false;
  }
});
$('gps').addEventListener('click', () => {
  if (!navigator.geolocation) {
    message('position-message', 'Localisation indisponible. Tu peux choisir un point sur la carte.');
    return;
  }
  message('position-message', 'Recherche de la position…');
  navigator.geolocation.getCurrentPosition(
    ({coords}) => setLocation(coords.latitude, coords.longitude),
    () => message('position-message', 'Position indisponible. Tu peux choisir un point sur la carte.'),
    {timeout: 10000}
  );
});
$('pick').addEventListener('click', () => {
  if (!map) {
    message('position-message', 'La carte est indisponible. Tu peux continuer sans position.');
    return;
  }
  choosing = true;
  message('map-message', 'Clique sur le lieu du problème pour le placer.');
  $('explorer').scrollIntoView();
});
$('edit-form').addEventListener('input', () => { edited = true; });
$('edit-form').addEventListener('submit', async event => {
  event.preventDefault();
  try {
    await request('/api/incidents/current', {
      method: 'PATCH', headers: auth(true),
      body: JSON.stringify({
        description: $('edit-description').value, severity: $('edit-severity').value,
        map_visible: $('edit-public').checked && !$('edit-public').disabled
      })
    });
    edited = false;
    await track();
    message('tracking-message', 'Précisions enregistrées.');
    loadPublicPoints();
  } catch (error) {
    message('tracking-message', error.message, true);
  }
});
$('copy').addEventListener('click', async () => {
  const privateLink = location.origin + '/#suivi=' + token;
  try {
    await navigator.clipboard.writeText(privateLink);
    message('tracking-message', 'Lien privé copié.');
  } catch {
    history.replaceState(null, '', privateLink);
    message('tracking-message', 'Copie le lien depuis la barre d’adresse.');
  }
});
$('show-demo').addEventListener('change', renderPoints);
function navigateFragment() {
  const fragment = location.hash.slice(1).replace(/^suivi=/, '');
  if (/^[0-9a-f]{32}\.[0-9a-f]{64}$/.test(fragment)) openTrack(fragment, false);
  if (fragment === 'signaler') {
    $('track').hidden = true;
    $('signaler').hidden = false;
    token = '';
    clearTimeout(poll);
    $('signaler').scrollIntoView();
  }
}
window.addEventListener('hashchange', navigateFragment);
navigateFragment();
setupMap().then(loadPublicPoints);
