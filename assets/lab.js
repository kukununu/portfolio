(() => {
  "use strict";

  const examples = Object.freeze({
    kazakh: Object.freeze({
      lang: "kk",
      reference: "Бүгін біз жаңа тақырыпты бірге талқылаймыз.",
      hypothesis: "Бүгін біз жаңа тақырыпты талқыладық.",
      note: "The candidate drops “бірге” (together) and changes the last verb."
    }),
    russian: Object.freeze({
      lang: "ru",
      reference: "После звонка откройте тетрадь на второй странице.",
      hypothesis: "После звонка откройте тетрадь на третьей странице пожалуйста.",
      note: "“Second” becomes “third,” and the candidate adds “please.” The changed page number matters more than the extra politeness, but WER counts both edits equally."
    }),
    mixed: Object.freeze({
      lang: "kk",
      reference: "Келесі мысалды тақтаға жазамыз и проверим ответ.",
      hypothesis: "Келесі мысалды тақтаға жазамыз проверим ответ.",
      note: "A Kazakh sentence switches into Russian at “и проверим ответ” (and we'll check the answer). The candidate drops the conjunction."
    }),
    short: Object.freeze({
      lang: "kk",
      reference: "Қайталаңыз.",
      hypothesis: "Қайталаңыз қайта тағы.",
      note: "The single reference word is correct, but two extra words make WER 200%."
    })
  });

  function normalizeText(text) {
    return String(text ?? "").normalize("NFC").toLowerCase().normalize("NFC")
      .replace(/[^\p{L}\p{M}\p{N}]+/gu, " ").trim();
  }

  function alignSequences(reference, hypothesis) {
    const rows = reference.length + 1;
    const cols = hypothesis.length + 1;
    const matrix = new Uint32Array(rows * cols);
    const at = (row, col) => row * cols + col;
    for (let row = rows - 1; row >= 0; row--) matrix[at(row, cols - 1)] = rows - 1 - row;
    for (let col = cols - 1; col >= 0; col--) matrix[at(rows - 1, col)] = cols - 1 - col;
    for (let row = rows - 2; row >= 0; row--) {
      for (let col = cols - 2; col >= 0; col--) {
        const cost = reference[row] === hypothesis[col] ? 0 : 1;
        matrix[at(row, col)] = Math.min(
          matrix[at(row + 1, col + 1)] + cost,
          matrix[at(row + 1, col)] + 1,
          matrix[at(row, col + 1)] + 1
        );
      }
    }
    let row = 0, col = 0, matches = 0, substitutions = 0, deletions = 0, insertions = 0;
    const alignment = [];
    while (row < reference.length || col < hypothesis.length) {
      const cost = matrix[at(row, col)];
      const left = row < reference.length;
      const right = col < hypothesis.length;
      if (left && right && reference[row] === hypothesis[col] && cost === matrix[at(row + 1, col + 1)]) {
        alignment.push({ type: "match", reference: reference[row++], hypothesis: hypothesis[col++] });
        matches++;
      } else if (left && cost === matrix[at(row + 1, col)] + 1) {
        alignment.push({ type: "deletion", reference: reference[row++], hypothesis: null });
        deletions++;
      } else if (left && right && cost === matrix[at(row + 1, col + 1)] + 1) {
        alignment.push({ type: "substitution", reference: reference[row++], hypothesis: hypothesis[col++] });
        substitutions++;
      } else {
        alignment.push({ type: "insertion", reference: null, hypothesis: hypothesis[col++] });
        insertions++;
      }
    }
    return { distance: matrix[0], referenceLength: reference.length, matches, substitutions, deletions, insertions, alignment };
  }

  function scoreTranscripts(reference, hypothesis) {
    const normalizedReference = normalizeText(reference);
    const normalizedHypothesis = normalizeText(hypothesis);
    const words = alignSequences(normalizedReference ? normalizedReference.split(" ") : [], normalizedHypothesis ? normalizedHypothesis.split(" ") : []);
    const characters = alignSequences(Array.from(normalizedReference.replace(/ /g, "")), Array.from(normalizedHypothesis.replace(/ /g, "")));
    return {
      wer: words.referenceLength ? 100 * words.distance / words.referenceLength : null,
      cer: characters.referenceLength ? 100 * characters.distance / characters.referenceLength : null,
      words,
      characters
    };
  }

  if (typeof module === "object" && module.exports) {
    module.exports = { normalizeText, alignSequences, scoreTranscripts, examples };
  }
  if (typeof document === "undefined") return;

  const find = (id) => document.getElementById(id);
  const reference = find("lab-reference");
  const candidate = find("lab-hypothesis");
  const reset = find("lab-reset");
  if (!reference || !candidate || !reset) return;
  const selectors = Array.from(document.querySelectorAll("[data-case]"));
  const formatter = new Intl.NumberFormat("en", { maximumFractionDigits: 1 });
  const percent = (value) => value === null ? "—" : formatter.format(value) + "%";
  const labels = {
    match: { symbol: "=", name: "Match" },
    substitution: { symbol: "~", name: "Changed" },
    deletion: { symbol: "−", name: "Missing" },
    insertion: { symbol: "+", name: "Added" }
  };
  let selected = "kazakh";
  let pending;

  function describeEdits(stats, unit) {
    if (!stats.referenceLength) return "No reference " + unit + "s";
    return stats.distance + (stats.distance === 1 ? " edit / " : " edits / ") +
      stats.referenceLength + " " + unit + (stats.referenceLength === 1 ? "" : "s");
  }

  function render(announce = true) {
    const { wer, cer, words, characters } = scoreTranscripts(reference.value, candidate.value);
    find("lab-wer").textContent = percent(wer);
    find("lab-cer").textContent = percent(cer);
    find("lab-word-count").textContent = describeEdits(words, "word");
    find("lab-character-count").textContent = describeEdits(characters, "character");
    find("lab-sub").textContent = words.substitutions;
    find("lab-del").textContent = words.deletions;
    find("lab-ins").textContent = words.insertions;
    const tiles = document.createDocumentFragment();
    for (const step of words.alignment) {
      const tile = document.createElement("li");
      const marker = document.createElement("span");
      const expected = document.createElement("span");
      const actual = document.createElement("span");
      const label = labels[step.type];
      tile.className = "lab-tile lab-" + step.type;
      marker.className = "lab-tile-status";
      marker.textContent = label.symbol + " " + label.name;
      expected.className = "lab-tile-word";
      actual.className = "lab-tile-word";
      expected.textContent = step.reference ?? "—";
      actual.textContent = step.hypothesis ?? "—";
      expected.lang = reference.lang;
      actual.lang = candidate.lang;
      const expectedLabel = document.createElement("span");
      const actualLabel = document.createElement("span");
      expectedLabel.className = "lab-sr";
      actualLabel.className = "lab-sr";
      expectedLabel.textContent = "Reference: ";
      actualLabel.textContent = "Candidate: ";
      expected.prepend(expectedLabel);
      actual.prepend(actualLabel);
      tile.append(marker, expected, actual);
      tiles.append(tile);
    }
    find("lab-alignment").replaceChildren(tiles);
    find("lab-empty").hidden = words.alignment.length > 0;
    if (announce) find("lab-live").textContent = wer === null
      ? "Enter a reference to calculate error rates."
      : "Word error rate " + percent(wer) + ". Character error rate " + percent(cer) +
        ". " + describeEdits(words, "word") + ".";
  }

  function selectCase(key, announce = true) {
    const example = examples[key];
    if (!example) return;
    selected = key;
    clearTimeout(pending);
    reference.value = example.reference;
    candidate.value = example.hypothesis;
    reference.lang = example.lang;
    candidate.lang = example.lang;
    find("lab-example-note").textContent = example.note;
    for (const button of selectors) button.setAttribute("aria-pressed", String(button.dataset.case === selected));
    render(announce);
  }

  for (const button of selectors) button.addEventListener("click", () => selectCase(button.dataset.case));
  for (const field of [reference, candidate]) field.addEventListener("input", () => {
    clearTimeout(pending);
    render(false);
    pending = setTimeout(() => render(true), 350);
  });
  reset.addEventListener("click", () => selectCase(selected));
  selectCase(selected, false);
})();
