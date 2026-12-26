// CloudFront runs this before it looks for a file of the site. An address like /games/ABCD is the
// app's own, so it gets the page, as `try_files` does in web/nginx.conf. Only files have a dot.
function handler(event) {
  var request = event.request;
  if (request.uri.split("/").pop().indexOf(".") === -1) request.uri = "/index.html";
  return request;
}
