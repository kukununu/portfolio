'use strict';
/* Run from any directory: node --test tests/lab.test.cjs */
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {normalizeText, alignSequences, scoreTranscripts, examples} = require('../assets/lab.js');
const r = (ref, hyp) => scoreTranscripts(ref, hyp);
const counts = x => [x.substitutions, x.deletions, x.insertions, x.matches, x.distance];
const near = (actual, expected) => assert.ok(Math.abs(actual - expected) < 0.051, String(actual) + ' ~= ' + String(expected));

test('exact Kazakh comparison, case insensitive and punctuation neutral', () => {
  const x = r('СӘЛЕМ, Әлем!', 'сәлем әлем');
  assert.equal(x.wer, 0);
  assert.equal(x.cer, 0);
  assert.deepEqual(counts(x.words), [0, 0, 0, 2, 0]);
});

test('one changed character, one whole word error', () => {
  const x = r('мектеп', 'мектеб');
  assert.equal(x.wer, 100);
  near(x.cer, 100 / 6);
  assert.deepEqual(counts(x.words), [1, 0, 0, 0, 1]);
  assert.deepEqual(counts(x.characters), [1, 0, 0, 5, 1]);
});

test('substitution, deletion and insertion are counted separately', () => {
  assert.deepEqual(counts(r('мы идём в школу', 'мы идём в парк').words), [1, 0, 0, 3, 1]);
  assert.deepEqual(counts(r('мы идём в школу', 'мы идём школу').words), [0, 1, 0, 3, 1]);
  assert.deepEqual(counts(r('мы идём в школу', 'мы быстро идём в школу').words), [0, 0, 1, 4, 1]);
  const x = r('біз бүгін жылы саябаққа бардық', 'біз таңертең бүгін салқын саябаққа');
  const w = x.words;
  assert.equal(w.substitutions + w.deletions + w.insertions, w.distance);
  assert.equal(w.substitutions + w.deletions + w.matches, w.referenceLength);
  assert.equal(w.substitutions + w.insertions + w.matches, 5);
});

test('WER can exceed 100 percent when extra words exceed reference length', () => {
  const x = r('иә', 'иә точно бүгін');
  assert.equal(x.wer, 200);
  assert.deepEqual(counts(x.words), [0, 0, 2, 1, 2]);
});

test('zero denominator undefined; missing hypothesis means deletions', () => {
  for (const [ref, hyp] of [['', ''], [' ... ', 'бар'], [' ', ' . ']]) {
    assert.equal(r(ref, hyp).wer, null);
    assert.equal(r(ref, hyp).cer, null);
  }
  const x = r('екі сөз', '');
  assert.equal(x.wer, 100);
  assert.equal(x.cer, 100);
  assert.deepEqual(counts(x.words), [0, 2, 0, 0, 2]);
});

test('Unicode canonical normalization, numeric tokens, whitespace and punctuation', () => {
  assert.equal(normalizeText('  ЁЖ — 2026 г. '), 'ёж 2026 г');
  assert.equal(r('маи\u0306', 'май').wer, 0);
  assert.equal(r('сөйлесеміз', 'соилесемиз').wer, 100); // locale letters retain meaning
  assert.equal(r('ү\u0301', 'ү\u0301').cer, 0);
});

test('normalization does not cause code mixing to delete either script', () => {
  const x = r('Бүгін мы разбираем дроби', 'Сегодня мы разбираем дроби');
  near(x.wer, 25);
  assert.deepEqual(counts(x.words), [1, 0, 0, 3, 1]);
});

test('additions and deletions invert, preserving unit distance', () => {
  const forward = alignSequences(['а', 'б', 'а'], ['б', 'в', 'а', 'г']);
  const reverse = alignSequences(['б', 'в', 'а', 'г'], ['а', 'б', 'а']);
  assert.equal(forward.distance, reverse.distance);
  assert.equal(forward.insertions - forward.deletions, 1);
  assert.equal(reverse.deletions - reverse.insertions, 1);
});

test('bundled examples match all reported counts and metrics', () => {
  const expected = {
    kazakh: [100 * 2 / 6, 800 / 37, 1, 1, 0],
    russian: [100 * 2 / 7, 800 / 21, 1, 0, 1],
    mixed: [100 / 7, 100 / 41, 0, 1, 0],
    short: [200, 90, 0, 0, 2],
  };
  for (const [key, v] of Object.entries(expected)) {
    const {reference, hypothesis} = examples[key];
    const s = r(reference, hypothesis);
    near(s.wer, v[0]); near(s.cer, v[1]);
    assert.deepEqual(counts(s.words).slice(0, 3), v.slice(2));
  }
});
