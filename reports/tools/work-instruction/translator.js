'use strict';

const spreadsheetNS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main';
const drawingNS = 'http://schemas.openxmlformats.org/drawingml/2006/main';
const korean = /[\u1100-\u11ff\u3130-\u318f\uac00-\ud7af]/u;
const normalize = text => text.normalize('NFC').replace(/\s+/gu, ' ').trim();
const glossary = new Map(window.workInstructionGlossary.map(([from, to]) => [normalize(from), to]));
const byId = id => document.getElementById(id);
const elements = (node, ns, name) => Array.from(node.getElementsByTagNameNS(ns, name));
const xmlParser = new DOMParser();
const serializer = new XMLSerializer();

let current;
let busy = false;

function readXml(source) {
  const doc = xmlParser.parseFromString(source, 'application/xml');
  if (doc.querySelector('parsererror')) throw new Error('엑셀 내부 XML을 읽을 수 없습니다.');
  return doc;
}

function textRuns(node, ns) {
  return elements(node, ns, 't').filter(run => run.parentNode.localName !== 'rPh');
}

async function readWorkbook(file) {
  if (!/\.xlsx$/i.test(file.name)) throw new Error('.xlsx 형식의 파일을 선택해 주세요.');
  const zip = await JSZip.loadAsync(await file.arrayBuffer());
  if (!zip.file('xl/workbook.xml')) throw new Error('유효한 Excel 통합 문서가 아닙니다.');

  const entries = new Map();
  const parts = new Map();
  const shared = [];
  const add = (nodes, location) => {
    const source = nodes.map(node => node.textContent).join('');
    if (!korean.test(source)) return null;
    if (!entries.has(source)) {
      entries.set(source, { source, english: glossary.get(normalize(source)) || '', occurrences: [], locations: new Set() });
    }
    const entry = entries.get(source);
    entry.occurrences.push(nodes);
    if (location) entry.locations.add(location);
    return entry;
  };

  const sheets = new Map();
  const workbook = readXml(await zip.file('xl/workbook.xml').async('string'));
  const workbookRels = zip.file('xl/_rels/workbook.xml.rels');
  if (workbookRels) {
    const relationships = readXml(await workbookRels.async('string'));
    const paths = new Map(Array.from(relationships.documentElement.children, rel => {
      const target = rel.getAttribute('Target');
      const path = new URL(target, 'https://workbook.invalid/xl/workbook.xml').pathname.slice(1);
      return [rel.getAttribute('Id'), path];
    }));
    for (const sheet of elements(workbook, spreadsheetNS, 'sheet')) {
      const id = sheet.getAttributeNS('http://schemas.openxmlformats.org/officeDocument/2006/relationships', 'id');
      sheets.set(paths.get(id), sheet.getAttribute('name'));
    }
  }

  const sharedPath = 'xl/sharedStrings.xml';
  if (zip.file(sharedPath)) {
    const doc = readXml(await zip.file(sharedPath).async('string'));
    parts.set(sharedPath, doc);
    elements(doc, spreadsheetNS, 'si').forEach((item, index) => {
      shared[index] = add(textRuns(item, spreadsheetNS));
    });
  }

  const supported = Object.keys(zip.files).filter(path =>
    /^xl\/(worksheets\/[^/]+|drawings\/drawing[^/]+)\.xml$/.test(path)
  );
  for (const path of supported) {
    const doc = readXml(await zip.file(path).async('string'));
    parts.set(path, doc);
    if (path.startsWith('xl/drawings/')) {
      const label = path.split('/').pop().replace('.xml', '');
      elements(doc, drawingNS, 'p').forEach(paragraph => add(textRuns(paragraph, drawingNS), label));
      continue;
    }
    for (const cell of elements(doc, spreadsheetNS, 'c')) {
      if (elements(cell, spreadsheetNS, 'f').length) continue;
      const location = `${sheets.get(path) || path.split('/').pop()}!${cell.getAttribute('r') || '?'}`;
      const type = cell.getAttribute('t');
      const value = elements(cell, spreadsheetNS, 'v')[0];
      if (type === 's' && value) shared[Number(value.textContent)]?.locations.add(location);
      if (type === 'inlineStr') add(textRuns(cell, spreadsheetNS), location);
      if (type === 'str' && value) add([value], location);
    }
  }

  return { zip, parts, entries: [...entries.values()], name: file.name };
}

function status(message, kind = '') {
  byId('status').textContent = message;
  byId('status').className = kind;
}

function unresolved(entry) {
  return !entry.english.trim() || korean.test(entry.english);
}

function refresh() {
  const entries = current?.entries || [];
  const remaining = entries.filter(unresolved).length;
  byId('choose').disabled = busy;
  byId('actions').hidden = !current;
  byId('review').hidden = !entries.length;
  byId('download').disabled = busy;
  byId('download').textContent = remaining ? '검토본 Excel 다운로드' : '영문 Excel 다운로드';
  byId('auto').disabled = busy || !remaining || !window.Translator;
  byId('note').hidden = !current || !remaining;
  byId('note').textContent = window.Translator
    ? '자동 번역은 브라우저의 기기 내 번역 기능을 사용합니다. 이름과 전문 용어는 확인해 주세요.'
    : '이 브라우저에서는 추가 자동 번역을 사용할 수 없습니다. 남은 문구의 영문을 표에 입력해 주세요.';
  byId('summary').textContent = `문구 ${entries.length}개 · 번역 완료 ${entries.length - remaining}개 · 검토 필요 ${remaining}개`;
}

function render() {
  refresh();
  const showAll = byId('show-all').checked;
  const entries = (current?.entries || []).filter(entry => showAll || unresolved(entry));
  byId('table').hidden = !entries.length;
  byId('rows').replaceChildren(...entries.map(entry => {
    const row = document.createElement('tr');
    const locations = [...entry.locations];
    row.insertCell().textContent = locations.slice(0, 2).join(', ') + (locations.length > 2 ? ` 외 ${locations.length - 2}곳` : '');
    row.cells[0].title = locations.join(', ');
    row.insertCell().textContent = entry.source;
    const input = document.createElement('textarea');
    input.setAttribute('aria-label', `${entry.source} 영문 번역`);
    input.value = entry.english;
    input.disabled = busy;
    input.addEventListener('input', () => {
      entry.english = input.value;
      refresh();
    });
    row.insertCell().append(input);
    return row;
  }));
}

async function load(file) {
  if (!file || busy) return;
  busy = true;
  current = null;
  render();
  status('엑셀에서 번역할 문구를 읽는 중입니다.');
  try {
    current = await readWorkbook(file);
    status(current.entries.length ? `${file.name} · 기본 용어집 번역 완료` : `${file.name} · 번역할 한글 문구가 없습니다.`);
  } catch (error) {
    status(error.message, 'error');
  } finally {
    busy = false;
    render();
  }
}

async function translateRemaining() {
  if (!current || busy || !window.Translator) return;
  busy = true;
  render();
  const options = { sourceLanguage: 'ko', targetLanguage: 'en' };
  let translator;
  let failures = 0;
  try {
    status('기기 내 번역 모델을 준비하는 중입니다.');
    translator = await window.Translator.create(options);
    const remaining = current.entries.filter(entry => unresolved(entry) && !entry.english.trim());
    for (const [index, entry] of remaining.entries()) {
      status(`남은 문구 번역 중 · ${index + 1}/${remaining.length}`);
      try {
        entry.english = (await translator.translate(entry.source)).trim();
      } catch {
        failures++;
      }
    }
    byId('show-all').checked = true;
    status(failures ? `자동 번역 완료 · ${failures}개 문구는 직접 입력해 주세요.` : '자동 번역이 완료되었습니다. 영문 문구를 확인해 주세요.', failures ? 'warning' : '');
  } catch {
    status('이 기기에서 한국어 번역 모델을 시작할 수 없습니다. 표에서 영문을 직접 입력해 주세요.', 'warning');
  } finally {
    translator?.destroy();
    busy = false;
    render();
  }
}

async function download() {
  if (!current || busy) return;
  busy = true;
  render();
  const remaining = current.entries.filter(unresolved).length;
  try {
    const output = current.zip.clone();
    output.files = Object.assign(Object.create(null), current.zip.files);
    const replacements = new Map();
    for (const entry of current.entries) {
      if (!unresolved(entry)) {
        for (const nodes of entry.occurrences) {
          replacements.set(nodes[0], entry.english.trim());
          nodes.slice(1).forEach(node => replacements.set(node, ''));
        }
      }
    }
    // Patch a cloned XML tree so repeat downloads always start from the original.
    for (const [path, doc] of current.parts) {
      const originals = Array.from(doc.getElementsByTagName('*'));
      if (!originals.some(node => replacements.has(node))) continue;
      const copy = doc.cloneNode(true);
      const copies = copy.getElementsByTagName('*');
      originals.forEach((node, index) => {
        if (replacements.has(node)) copies[index].textContent = replacements.get(node);
      });
      output.file(path, serializer.serializeToString(copy));
    }
    const blob = await output.generateAsync({
      type: 'blob',
      mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      compression: 'DEFLATE'
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = current.name.replace(/\.xlsx$/i, remaining ? '_EN_REVIEW.xlsx' : '_EN.xlsx');
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    status(remaining ? `검토본을 저장했습니다. 미검토 문구 ${remaining}개는 원문으로 남아 있습니다.` : '영문 작업지시서를 저장했습니다.', remaining ? 'warning' : '');
  } catch (error) {
    status(`엑셀을 저장할 수 없습니다. ${error.message}`, 'error');
  } finally {
    busy = false;
    render();
  }
}

byId('choose').addEventListener('click', () => byId('file').click());
byId('file').addEventListener('change', event => {
  load(event.target.files[0]);
  event.target.value = '';
});
byId('show-all').addEventListener('change', render);
byId('auto').addEventListener('click', translateRemaining);
byId('download').addEventListener('click', download);
const drop = byId('drop');
drop.addEventListener('dragover', event => {
  event.preventDefault();
  drop.setAttribute('data-active', '');
});
drop.addEventListener('dragleave', () => drop.removeAttribute('data-active'));
drop.addEventListener('drop', event => {
  event.preventDefault();
  drop.removeAttribute('data-active');
  load(event.dataTransfer.files[0]);
});
