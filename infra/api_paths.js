// CloudFront runs this before it passes a request on to the API, which knows nothing of the prefix.
function handler(event) {
  var request = event.request;
  request.uri = request.uri.replace(/^\/api/, "");
  return request;
}
