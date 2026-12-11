package main

import (
	"bytes"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"time"
)

const (
	browserOrigin = "chrome-extension://bgipikglgpojplceibcebknjahbneajc/"
	maxMessage    = 128 * 1024
)

type ticket struct {
	Domain  string `json:"domain"`
	Token   string `json:"token"`
	Port    int    `json:"port"`
	Expires int64  `json:"expires"`
}

type request struct {
	Action string `json:"action"`
	Domain string `json:"domain"`
	Token  string `json:"token"`
}

type reply struct {
	OK     bool   `json:"ok"`
	Reason string `json:"reason,omitempty"`
	Domain string `json:"domain,omitempty"`
	Token  string `json:"token,omitempty"`
}

func readMessage(r io.Reader) ([]byte, error) {
	var length uint32
	if err := binary.Read(r, binary.LittleEndian, &length); err != nil {
		return nil, err
	}
	if length == 0 || length > maxMessage {
		return nil, fmt.Errorf("invalid browser message size")
	}
	body := make([]byte, length)
	_, err := io.ReadFull(r, body)
	return body, err
}

func writeMessage(w io.Writer, response reply) {
	body, err := json.Marshal(response)
	if err == nil && binary.Write(w, binary.LittleEndian, uint32(len(body))) == nil {
		_, _ = w.Write(body)
	}
}

func handle(body []byte, pending ticket) reply {
	if pending.Expires <= time.Now().UnixMilli() || len(pending.Token) != 64 ||
		pending.Port <= 0 || pending.Port > 65535 ||
		(pending.Domain != "douyin.com" && pending.Domain != "tiktok.com") {
		return reply{Reason: "inactive"}
	}
	var input request
	if err := json.Unmarshal(body, &input); err != nil {
		return reply{Reason: "invalid"}
	}
	if input.Action == "prepare" {
		return reply{OK: true, Domain: pending.Domain, Token: pending.Token}
	}
	if input.Action != "sync" || input.Domain != pending.Domain || input.Token != pending.Token {
		return reply{Reason: "invalid"}
	}
	url := fmt.Sprintf("http://127.0.0.1:%d/sync", pending.Port)
	req, err := http.NewRequest(http.MethodPost, url, bytes.NewReader(body))
	if err != nil {
		return reply{Reason: "inactive"}
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("Authorization", "Bearer "+pending.Token)
	client := &http.Client{
		Transport: &http.Transport{DisableKeepAlives: true},
		Timeout:   5 * time.Second,
		CheckRedirect: func(_ *http.Request, _ []*http.Request) error {
			return http.ErrUseLastResponse
		},
	}
	response, err := client.Do(req)
	if err != nil {
		return reply{Reason: "inactive"}
	}
	defer response.Body.Close()
	var result reply
	if err := json.NewDecoder(io.LimitReader(response.Body, 1024)).Decode(&result); err != nil {
		return reply{Reason: "inactive"}
	}
	return reply{OK: result.OK, Reason: result.Reason}
}

func main() {
	if len(os.Args) < 2 || os.Args[1] != browserOrigin {
		return
	}
	body, err := readMessage(os.Stdin)
	if err != nil {
		writeMessage(os.Stdout, reply{Reason: "invalid"})
		return
	}
	root, err := os.UserConfigDir()
	if err != nil {
		writeMessage(os.Stdout, reply{Reason: "inactive"})
		return
	}
	raw, err := os.ReadFile(filepath.Join(root, "拾影下载", "browser-sync.json"))
	var pending ticket
	if err != nil || json.Unmarshal(raw, &pending) != nil {
		writeMessage(os.Stdout, reply{Reason: "inactive"})
		return
	}
	writeMessage(os.Stdout, handle(body, pending))
}
