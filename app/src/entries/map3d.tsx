/**
 * /3d-map/ (the 3D map's own page from D-453 until the front lane's D-4xx, when Paul made it the home page again):
 * sends any address here to the home page with its query and hash intact, so shared links keep working.
 */
// a page that only passes the visitor on does not offer the app for install: without this the browser starts reading
// the manifest's icons here and the move to the home page cuts that download off (an error in the console)
document.querySelector('link[rel="manifest"]')?.remove();
window.location.replace(`${import.meta.env.BASE_URL}${window.location.search}${window.location.hash}`);
