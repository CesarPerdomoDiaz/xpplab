package main

import (
	"io"
	"net/http"
)

// Only the installer download passed signed length and release-selection
// checks. Metadata and notes are deliberately excluded from the progress bar.
type observedLength struct{}

type progressTransport struct {
	http.RoundTripper
	report func(received, total int64)
}

func (transport progressTransport) RoundTrip(request *http.Request) (*http.Response, error) {
	response, err := transport.RoundTripper.RoundTrip(request)
	total, observe := request.Context().Value(observedLength{}).(int64)
	if err == nil && observe && response.StatusCode == http.StatusOK {
		transport.report(0, total)
		response.Body = &progressBody{ReadCloser: response.Body, total: total, report: transport.report}
	}
	return response, err
}

type progressBody struct {
	io.ReadCloser
	total, received, reported int64
	report                    func(received, total int64)
}

func (body *progressBody) Read(buffer []byte) (int, error) {
	count, err := body.ReadCloser.Read(buffer)
	body.received = min(body.total, body.received+int64(count))
	if body.received-body.reported >= 512<<10 ||
		(body.received == body.total && body.reported < body.total) {
		body.report(body.received, body.total)
		body.reported = body.received
	}
	return count, err
}
