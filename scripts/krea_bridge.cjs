'use strict';
// Runs one DSHProxy video command and prints one JSON answer.
// Input, on standard input: {"root": "<DSHProxy folder>", "args": ["quote", "seedance-2.5", "krea", ...]}.
// The prompt travels on standard input, never on a command line. This file
// holds no credential: the Krea sign-in stays inside DSHProxy's own helper.
// It does not decide anything; scene_job.py does.
const path = require('node:path');

let input = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (chunk) => { input += chunk; });
process.stdin.on('end', async () => {
  let reply;
  try {
    const { root, args } = JSON.parse(input);
    if (typeof root !== 'string' || !Array.isArray(args) || !args.every((a) => typeof a === 'string')) throw new Error('bad request');
    const { run, capabilities } = require(path.join(root, 'src', 'video', 'command.js'));
    if (args[0] === 'motion' && ['pin','export'].includes(args[1]) &&
        (!Array.isArray(capabilities) || !capabilities.includes('motion-saved-version'))) {
      throw Object.assign(new Error('No immutable Motion version support. Nothing sent.'), {code:'KREA_REFUSED'});
    }
    let printed = '';
    await run(args, (text) => { printed += text; });
    reply = { ok: true, data: JSON.parse(printed) };
  } catch (error) {
    reply = { ok: false, code: (error && error.code) || '', message: String((error && error.message) || error).slice(0, 300) };
  }
  process.stdout.write(`${JSON.stringify(reply)}\n`);
});
