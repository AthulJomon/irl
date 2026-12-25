// Maestro runs this inside the flow. CODE_URL points at a tiny local page that serves the newest
// sign-in code from the test server's log (tests/e2e/maestro/code_server.py), because in ENV=dev
// the backend writes codes to its log instead of sending an SMS.
var code = null;
for (var i = 0; i < 20 && !code; i++) {
  var res = http.get(CODE_URL);
  if (res.ok && /^\d{6}$/.test(res.body.trim())) code = res.body.trim();
}
if (!code) throw new Error('No sign-in code found at ' + CODE_URL);
output.code = code;
