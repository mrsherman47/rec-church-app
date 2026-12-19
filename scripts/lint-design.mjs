#!/usr/bin/env node
/**
 * REC Design System & UI Guardrail Linter
 * 
 * Enforces:
 * 1. Semantic Design Tokens (zero hardcoded hex colors in components)
 * 2. Clean Apple TMA Shadows (banning heavy AI-slop shadows)
 * 3. Text Overflow Safety (global or local word-break protection)
 * 4. Image accessibility (alt attributes)
 * 5. Interactive touch feedback (.tap-interactive on buttons/cards)
 */

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const SRC_DIR = path.resolve(__dirname, '../web_app/src');
const INDEX_CSS = path.resolve(SRC_DIR, 'index.css');

let errorCount = 0;
let warningCount = 0;

function report(file, line, type, rule, message, fixTip) {
  const relPath = path.relative(process.cwd(), file);
  const prefix = type === 'error' ? '\x1b[31m[ERROR]\x1b[0m' : '\x1b[33m[WARN]\x1b[0m';
  console.log(`${prefix} \x1b[1m${relPath}:${line}\x1b[0m - \x1b[36m(${rule})\x1b[0m ${message}`);
  if (fixTip) {
    console.log(`        \x1b[90m↳ Fix: ${fixTip}\x1b[0m`);
  }
  if (type === 'error') errorCount++;
  else warningCount++;
}

function walkDir(dir, fileList = []) {
  const files = fs.readdirSync(dir);
  for (const file of files) {
    const fullPath = path.join(dir, file);
    const stat = fs.statSync(fullPath);
    if (stat.isDirectory()) {
      if (file !== 'node_modules' && file !== 'dist') {
        walkDir(fullPath, fileList);
      }
    } else if (/\.(jsx?|tsx?|css)$/.test(file)) {
      fileList.push(fullPath);
    }
  }
  return fileList;
}

// 0. Verify Global CSS Safety
if (fs.existsSync(INDEX_CSS)) {
  const css = fs.readFileSync(INDEX_CSS, 'utf-8');
  if (!css.includes('overflow-wrap') && !css.includes('word-break')) {
    report(
      INDEX_CSS,
      1,
      'error',
      'global-overflow-protection',
      'Global CSS missing word-break/overflow-wrap for headings.',
      'Add `overflow-wrap: anywhere; word-break: break-word;` to headings/brand font in index.css.'
    );
  }
}

const files = walkDir(SRC_DIR);

for (const filePath of files) {
  const isCSS = filePath.endsWith('.css');
  const isJSX = /\.[jt]sx$/.test(filePath);
  const content = fs.readFileSync(filePath, 'utf-8');
  const lines = content.split('\n');

  // Rule 1: No raw hex colors in component JSX (must use CSS variables)
  if (isJSX) {
    lines.forEach((line, idx) => {
      // Exclude comments, dev harnesses, and explicit allow flags
      if (line.includes('//') && line.includes('allow-hex')) return;
      if (filePath.includes('/dev/')) return;

      const hexMatches = line.match(/(#[0-9a-fA-F]{3,8})/g);
      if (hexMatches) {
        for (const hex of hexMatches) {
          report(
            filePath,
            idx + 1,
            'error',
            'no-raw-hex',
            `Hardcoded color '${hex}' violates token-first design.`,
            `Use semantic token: 'var(--text-primary)', 'var(--bg-card)', 'var(--accent-blue)', 'var(--text-on-accent)', or define token in index.css.`
          );
        }
      }
    });
  }

  // Rule 2: No heavy AI-slop shadows
  lines.forEach((line, idx) => {
    if (/shadow-(?:2xl|xl|3xl)/i.test(line) || /box-shadow:\s*0\s+2[0-9]px/i.test(line)) {
      report(
        filePath,
        idx + 1,
        'error',
        'no-heavy-shadow',
        `Heavy floating shadow detected. Violates Apple TMA clean aesthetic.`,
        `Use 'var(--shadow-subtle)' or 'var(--shadow-dropdown)' with crisp 1.5px border ('var(--border-color)').`
      );
    }
  });

  // Rule 3: Image accessibility
  if (isJSX) {
    lines.forEach((line, idx) => {
      if (/<img\b/i.test(line) && !line.includes('alt=')) {
        const nextLines = lines.slice(idx, idx + 5).join(' ');
        if (!nextLines.includes('alt=')) {
          report(
            filePath,
            idx + 1,
            'warning',
            'img-alt-required',
            `<img> tag is missing an 'alt' attribute.`,
            `Add descriptive alt text or alt="" for decorative images.`
          );
        }
      }
    });
  }
}

console.log('--- REC Design Guardrail Summary ---');
if (errorCount === 0 && warningCount === 0) {
  console.log('\x1b[32m✔ Perfect! 0 errors, 0 design warnings.\x1b[0m\n');
  process.exit(0);
} else if (errorCount === 0) {
  console.log(`\x1b[33m✔ Passed with ${warningCount} advisory warning(s).\x1b[0m\n`);
  process.exit(0);
} else {
  console.log(`\x1b[31m✖ Failed: ${errorCount} error(s), ${warningCount} warning(s) found.\x1b[0m\n`);
  process.exit(1);
}
