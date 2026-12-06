'use strict';
const $ = id => document.getElementById(id);
const statuses = {nouveau: 'Nouveau', en_cours: 'En cours', resolu: 'Résolu'};
const severities = {faible: 'Faible', moderee: 'Modérée', elevee: 'Élevée', non_evaluee: 'Non évaluée'};
let token = '', preview, trackedPhoto, poll, edited = false;
let map, markers, choosing = false, selected, data = {incidents: [], demo: []};
let historyData = {sample: [], truncated: false}, historyReady = false, currentCaption = '';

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
  renderNearby();
}

function clearLocation() {
  $('latitude').value = $('longitude').value = '';
  $('publish').checked = false;
  $('publish').disabled = true;
  $('remove-location').hidden = true;
  $('nearby').hidden = true;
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
      $('analysis').textContent = report.ai_description_fr || report.ai_description || 'L’IA n’a pas produit de phrase pour cette photo.';
    }
    currentCaption = report.ai_description_fr || report.ai_description || '';
    $('analysis').lang = report.ai_description_fr || !report.ai_description ? 'fr' : 'en';
    $('original-caption').hidden = !report.ai_description_fr;
    $('original-ai').textContent = report.ai_description;
    $('reuse-caption').hidden = !currentCaption;
    $('ai-tags').textContent = report.ai_tags ? 'Éléments détectés · ' + report.ai_tags : '';
    $('intervention-history').replaceChildren(...report.history.map(entry =>
      node('li', statuses[entry.status] + ' · ' + new Date(entry.at).toLocaleString('fr-FR'))
    ));
    if (!edited) {
      $('edit-description').value = report.description;
      $('edit-severity').value = report.severity;
      $('edit-public').checked = report.map_visible;
      $('edit-public').disabled = !report.can_publish || report.map_hidden;
    }
    if (report.map_hidden) message('tracking-message', 'La fiche a été masquée sur la carte par la gestion.');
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
  contents.push(node('p', point.commune + ' · ' + statuses[point.status] + ' · Gravité ' + severities[point.severity].toLowerCase()));
  const image = node('img');
  image.alt = 'Photo du signalement';
  image.src = point.image;
  const enlarge = node('button', '', 'photo-button');
  enlarge.setAttribute('aria-label', 'Agrandir la photo');
  enlarge.append(image);
  enlarge.addEventListener('click', () => {
    $('dialog-image').src = point.image;
    $('photo-dialog').showModal();
  });
  image.onerror = () => enlarge.replaceWith(node('p', 'Photo indisponible.', 'muted'));
  contents.push(enlarge);
  if (point.description) contents.push(node('p', point.description));
  if (point.ai_description) {
    const caption = node('p', point.ai_description_fr || point.ai_description, 'muted');
    caption.lang = point.ai_description_fr ? 'fr' : 'en';
    contents.push(node('strong', 'Description de l’IA'), caption);
  }
  if (point.ai_tags) contents.push(node('p', 'Éléments détectés · ' + point.ai_tags, 'muted'));
  if (point.created_at) contents.push(node('p', 'Publié le ' + new Date(point.created_at).toLocaleDateString('fr-FR'), 'muted'));
  if (point.history?.length) {
    const timeline = node('ul', '', 'timeline');
    timeline.append(...point.history.map(entry => node('li',
      statuses[entry.status] + ' · ' + new Date(entry.at).toLocaleString('fr-FR'))));
    contents.push(timeline);
  }
  if (point.source) {
    const credit = node('a', point.credit);
    credit.href = point.source;
    const license = node('a', 'Licence de la photo');
    license.href = point.license;
    contents.push(credit, node('br'), license);
  }
  if (!point.id.startsWith('demo-')) {
    contents.push(confirmationPanel(point));
  }
  $('detail').replaceChildren(...contents);
}

function confirmationPanel(point) {
  const element = node('div');
  const count = node('p', 'Chargement des confirmations…', 'muted');
  const button = node('button', 'Je confirme que le problème est toujours présent', 'secondary');
  const endpoint = '/api/map/incidents/' + point.id + '/confirmations';
  const setCount = value => { count.textContent = (value > 200 ? '200+' : value) + ' confirmation(s)'; };
  request(endpoint).then(result => setCount(result.count)).catch(() => { count.textContent = 'Confirmations indisponibles.'; });
  button.addEventListener('click', async () => {
    button.disabled = true;
    try {
      const result = await request(endpoint, {method: 'POST'});
      setCount(result.count);
      button.textContent = result.added ? 'Confirmation enregistrée' : 'Déjà confirmé sur ce navigateur';
    } catch (error) {
      count.textContent = error.message;
      button.disabled = false;
    }
  });
  element.append(count, button);
  return element;
}

function renderNearby() {
  const section = $('nearby');
  const latitude = Number($('latitude').value);
  const longitude = Number($('longitude').value);
  const close = data.incidents.filter(point =>
    Math.hypot((point.latitude - latitude) * 111, (point.longitude - longitude) * 70) <= .15
  ).slice(0, 3);
  section.hidden = !latitude || !close.length;
  if (section.hidden) return;
  section.replaceChildren(node('strong', 'Ce problème est peut-être déjà signalé'));
  close.forEach(point => {
    const button = node('button', pointLabel(point).slice(0, 100), 'secondary');
    button.addEventListener('click', () => {
      $('filter-search').value = $('filter-commune').value = $('filter-severity').value = $('filter-status').value = '';
      renderPoints();
      details(point);
      map?.setView([point.latitude, point.longitude], 15);
      $('detail').scrollIntoView();
    });
    const row = node('p');
    row.append(button);
    section.append(row);
  });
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
  const real = data.incidents.filter(matchesFilters);
  const demo = $('show-demo').checked ? data.demo.filter(matchesFilters) : [];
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
    const label = point.commune;
    const zone = grid.get(label) || {label, count: 0, onClick: () => {
      $('filter-commune').value = label;
      renderPoints();
      map?.setView([point.latitude, point.longitude], 13);
    }};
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
  renderTrends();
}

function normalize(value) {
  return String(value || '').normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase().trim();
}

function matchesFilters(point) {
  const search = normalize($('filter-search').value);
  return (!$('filter-commune').value || point.commune === $('filter-commune').value)
    && (!$('filter-severity').value || point.severity === $('filter-severity').value)
    && (!$('filter-status').value || point.status === $('filter-status').value)
    && (!search || normalize([point.commune, point.description, point.ai_description_fr, point.ai_description, point.ai_tags].join(' ')).includes(search));
}

function renderTrends() {
  if (!historyReady) return;
  const days = Number($('trend-range').value);
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  start.setDate(start.getDate() - days + 1);
  const binSize = days === 7 ? 1 : 5;
  const samples = historyData.sample.filter(item =>
    (!$('filter-commune').value || item.commune === $('filter-commune').value)
    && (!$('filter-severity').value || item.severity === $('filter-severity').value)
  );
  const rows = [];
  for (let offset = 0; offset < days; offset += binSize) {
    const from = new Date(start);
    from.setDate(from.getDate() + offset);
    const to = new Date(from);
    to.setDate(to.getDate() + binSize);
    rows.push({
      label: from.toLocaleDateString('fr-FR', {day: 'numeric', month: 'short'}),
      count: samples.filter(item => item.created_at && new Date(item.created_at) >= from && new Date(item.created_at) < to).length
    });
  }
  bars($('trend-bars'), rows, Math.max(0, ...rows.map(row => row.count)));
  const delays = samples.filter(item => item.created_at && item.resolved_at && new Date(item.resolved_at) >= start)
    .map(item => (new Date(item.resolved_at) - new Date(item.created_at)) / 3600000)
    .filter(hours => Number.isFinite(hours) && hours >= 0)
    .sort((a, b) => a - b);
  const mid = Math.floor(delays.length / 2);
  const median = delays.length % 2 ? delays[mid] : (delays[mid - 1] + delays[mid]) / 2;
  const note = delays.length ? 'Délai médian de résolution · ' + new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 1}).format(median) + ' h (' + delays.length + ' résolu(s))'
    : 'Aucune résolution publique mesurable sur cette période.';
  $('median-resolution').textContent = note + (historyData.truncated ? ' Calcul limité à 500 fiches.' : '');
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
    renderNearby();
  } catch (error) {
    message('map-message', error.message, true);
  }
}

async function loadTrends() {
  try {
    historyData = await request('/api/map/statistics');
    historyReady = true;
    renderTrends();
  } catch {
    message('median-resolution', 'Historique temporairement indisponible.', true);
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
  map.on('zoomend', () => renderMarkers([...data.incidents, ...($('show-demo').checked ? data.demo : [])].filter(matchesFilters)));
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
    loadTrends();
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
    loadTrends();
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
$('filter-search').addEventListener('input', renderPoints);
for (const filter of ['filter-commune', 'filter-severity', 'filter-status']) {
  $(filter).addEventListener('change', renderPoints);
}
$('trend-range').addEventListener('change', renderTrends);
$('reuse-caption').addEventListener('click', () => {
  const field = $('edit-description');
  if (!field.value.trim()) field.value = currentCaption.slice(0, 500);
  else {
    message('tracking-message', 'Ta note contient déjà du texte. Efface-la pour la remplacer par la description IA.');
    return;
  }
  edited = true;
  field.focus();
});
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
loadTrends();
request('/assets/communes.json').then(communes => {
  const names = communes.map(commune => commune.name).sort((a, b) => a.localeCompare(b, 'fr'));
  $('filter-commune').append(...names.map(name => new Option(name, name)));
}).catch(() => message('map-message', 'La liste des communes est indisponible.', true));
