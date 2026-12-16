/**
 * Nightly Daily Summary starter.
 *
 * GitHub's own schedule for the Daily Summary has been starting hours late
 * or skipping nights, so this Google timer starts the GitHub run instead,
 * around 10:15pm Eastern every night (Google runs it within ~15 minutes).
 * GitHub's cron stays on as a backup; the run skips any center whose email
 * already went out, so nobody gets two.
 *
 * Setup (once):
 *   1. Project Settings → Script Properties → add GITHUB_TOKEN
 *      (fine-grained token, only this repo, Actions: Read and write).
 *   2. Run installTrigger() once from the editor.
 *   3. Optional: run startNightlyRun() to test it right away.
 */

var REPO     = 'mdiamond77/radius-morning-briefing';
var WORKFLOW = 'nightly_briefing.yml';
var ALERT_TO = 'mdiamond77@gmail.com';   // who hears about it if the start fails

function startNightlyRun() {
  var token = PropertiesService.getScriptProperties().getProperty('GITHUB_TOKEN');
  if (!token) {
    throw new Error('GITHUB_TOKEN is missing in Project Settings → Script Properties.');
  }
  var url = 'https://api.github.com/repos/' + REPO + '/actions/workflows/' + WORKFLOW + '/dispatches';
  var lastError = '';
  for (var attempt = 1; attempt <= 3; attempt++) {
    var resp = UrlFetchApp.fetch(url, {
      method: 'post',
      contentType: 'application/json',
      headers: {
        Authorization: 'Bearer ' + token,
        Accept: 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28'
      },
      payload: JSON.stringify({ ref: 'main' }),
      muteHttpExceptions: true
    });
    var code = resp.getResponseCode();
    if (code === 204) {
      console.log('Started the Daily Summary run (attempt ' + attempt + ').');
      return;
    }
    lastError = 'HTTP ' + code + ': ' + resp.getContentText().slice(0, 300);
    console.warn('Attempt ' + attempt + ' failed — ' + lastError);
    // 401/403/404 mean the token is wrong or expired; retrying won't help.
    if (code === 401 || code === 403 || code === 404) break;
    Utilities.sleep(30000);
  }
  MailApp.sendEmail(ALERT_TO,
    'Daily Summary timer could not start the GitHub run',
    'The Apps Script timer tried to start the Daily Summary but GitHub said:\n\n' + lastError +
    '\n\nIf this says 401 or 403, the GitHub token has probably expired: make a new one and ' +
    'paste it into the script\'s Project Settings → Script Properties → GITHUB_TOKEN.\n\n' +
    'GitHub\'s own (late) schedule is still on as a backup.');
  throw new Error(lastError);
}

/** Run once. Replaces any existing timer for startNightlyRun. */
function installTrigger() {
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'startNightlyRun') ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('startNightlyRun')
    .timeBased()
    .everyDays(1)
    .atHour(22)
    .nearMinute(15)
    .create();
  console.log('Nightly timer installed: about 10:15pm Eastern.');
}
