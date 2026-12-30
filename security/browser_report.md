# Real-browser E2E and attack report

35/35 passed

- PASS anonymous visit to /dashboard lands on /login
- PASS anonymous visit to /admin lands on /login
- PASS register via the form -> dashboard
- PASS XSS payload in display name is shown as text, not executed
- PASS session cookie is HttpOnly and invisible to page scripts
- PASS no token / secret in localStorage or sessionStorage
- PASS page scripts cannot find the backend address or any secret on window
- PASS wardrobe: upload three items through the UI
- PASS wardrobe: XSS payload in item name is inert
- PASS wardrobe: image loads through signed same-origin URL
- PASS wardrobe: edit item
- PASS makeup: live preview renders on a real face (real pipeline)
- PASS makeup: preview differs from the original
- PASS makeup: save full-resolution result
- PASS makeup: a photo with no face gives a clear message
- PASS try-on: built-in engine banner shown
- PASS try-on: generate result with a real person photo
- PASS stylist: recommendations appear and an outfit can be saved
- PASS creations: saved outfit and both results are listed
- PASS settings: consent toggle works and defaults to OFF
- PASS normal user is bounced from /admin and admin API returns 403
- PASS another origin cannot read the API with the victim's cookie (CORS)
- PASS another origin cannot perform actions as the victim (CSRF)
- PASS victim's data unchanged after the CSRF attempt
- PASS site cannot be framed by another origin (clickjacking)
- PASS every request stayed on the site's own origin (backend address never contacted/visible)
- PASS no served JS/HTML/JSON contains secrets, backend address or internal paths
- PASS API responses never contain password hashes or storage keys
- PASS sign out returns to /login and the old session is dead
- PASS after logout, protected pages redirect to /login
- PASS admin signs in with the same form and lands on /admin
- PASS admin console shows aggregates and NO images anywhere
- PASS admin can block a user (with confirmation) and the user is locked out
- PASS admin is bounced from user pages
- PASS no unexpected console/page errors during the whole run
