// The squares of a QR code, one line of 0 and 1 for each row: node qr.js TEXT
const dir = '/usr/share/nodejs/qrcode-terminal/vendor/QRCode';
const QRCode = require(dir), Level = require(dir + '/QRErrorCorrectLevel');
const q = new QRCode(-1, Level.M);
q.addData(Buffer.from(process.argv[2], 'utf8').toString('latin1'));
q.make();
console.log(q.modules.map(r => r.map(x => x ? 1 : 0).join('')).join('\n'));
