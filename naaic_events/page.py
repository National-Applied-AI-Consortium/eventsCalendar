"""index.html: the page that tells people how to subscribe to the calendar.

Plain and static, no outside files. The calendar's full address is built from the base
address; every link on the page is relative, so the page works unchanged on another domain.
"""
from __future__ import annotations

from html import escape

from .calendar_file import CALENDAR_NAME


def subscribe_page(base_url: str, calendar_file: str) -> bytes:
    """The page, published beside `calendar_file` (a path relative to `base_url`)."""
    return PAGE.format(url=escape(base_url + calendar_file), name=escape(CALENDAR_NAME),
                       file=escape(calendar_file)).encode("utf-8")


PAGE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name}: add them to your calendar</title>
<style>
  body {{ font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; line-height: 1.5;
         max-width: 40rem; margin: 0 auto; padding: 1rem 1.25rem 3rem; color: #1a1a1a; background: #fff; }}
  h1 {{ font-size: 1.6rem; margin-top: 1rem; }}
  h2 {{ font-size: 1.2rem; margin-top: 2rem; }}
  .address {{ display: flex; flex-wrap: wrap; gap: .5rem; margin: .5rem 0 1rem; }}
  .address input {{ flex: 1 1 16rem; min-width: 0; font: inherit; font-size: .95rem; padding: .5rem;
                   border: 1px solid #888; border-radius: 4px; background: #f6f6f6; color: inherit; }}
  button {{ font: inherit; padding: .5rem 1rem; border: 0; border-radius: 4px; background: #0b5cad;
           color: #fff; cursor: pointer; }}
  button:focus-visible, input:focus-visible, a:focus-visible {{ outline: 3px solid #f0a500; outline-offset: 2px; }}
  #copied {{ min-height: 1.5em; margin: 0; color: #1d6b2f; }}
  li {{ margin-bottom: .4rem; }}
  .note {{ background: #f3f6fa; border-left: 4px solid #0b5cad; padding: .5rem 1rem; }}
  @media (prefers-color-scheme: dark) {{
    body {{ color: #eee; background: #161616; }}
    .address input {{ background: #262626; border-color: #777; }}
    .note {{ background: #1f2933; }}
    #copied {{ color: #7fd18f; }}
    a {{ color: #8cc4ff; }}
  }}
</style>
</head>
<body>
<h1>{name} in your calendar</h1>
<p>Every event on naaic.ai, in a calendar you can add to Outlook. Once added, it stays up to date
by itself: new events appear, changed events are updated and events taken off the website disappear.
You can see it, but not change it.</p>

<h2>The calendar's address</h2>
<div class="address">
  <input id="address" type="text" readonly value="{url}" aria-label="The calendar's address" onclick="this.select()">
  <button type="button" id="copy">Copy</button>
</div>
<p id="copied" role="status"></p>

<h2>Add it to Outlook on the web</h2>
<ol>
  <li>Copy the address above.</li>
  <li>Open Outlook on the web and go to <b>Calendar</b>.</li>
  <li>Select <b>Add calendar</b>.</li>
  <li>Choose <b>Subscribe from web</b>.</li>
  <li>Paste the address, give the calendar a name (for example &ldquo;{name}&rdquo;) and select <b>Import</b>.</li>
</ol>
<p>The calendar then appears in your list of calendars, usually under <b>Other calendars</b>.</p>

<p class="note">Changes on the website reach your calendar within some hours, not at once.
Outlook decides when to look for them.</p>

<h2>Other calendar apps</h2>
<p>Google Calendar, Apple Calendar and most other calendar apps can add the same address.
Look for &ldquo;subscribe&rdquo; or &ldquo;add from a web address&rdquo;.</p>

<h2>Just once, without updates</h2>
<p>You can also <a href="{file}" download>download the calendar</a> and open it in your calendar app.
That copies today's events once; later changes will not reach you.</p>

<script>
  document.getElementById("copy").addEventListener("click", function () {{
    var field = document.getElementById("address"), done = document.getElementById("copied");
    function copied() {{ done.textContent = "Address copied."; }}
    function fallback() {{
      field.select();
      try {{ document.execCommand("copy"); copied(); }}
      catch (e) {{ done.textContent = "Select the address and copy it."; }}
    }}
    if (navigator.clipboard) {{ navigator.clipboard.writeText(field.value).then(copied, fallback); }}
    else {{ fallback(); }}
  }});
</script>
</body>
</html>
"""
