/**
 * /3d-map/ (the 3D map's own page from D-453 until the front lane's D-4xx, when Paul made it the home page again):
 * sends any address here to the home page with its query and hash intact, so shared links keep working.
 */
window.location.replace(`${import.meta.env.BASE_URL}${window.location.search}${window.location.hash}`);
