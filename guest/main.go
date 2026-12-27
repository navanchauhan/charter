// The first and only service in Charter's throwaway guest.
//
// It runs one check and reports the result on the serial console, which only root can open.
// The check runs as the judge user. A program that the check starts through $CHARTER_RUN runs
// as another user, which cannot read the oracle or see the judge's processes.
package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

const (
	judge      = 1000
	program    = 2000
	settings   = "/charter/settings.json"
	runner     = "/run/charter-run"
	broker     = "/run/judge/broker"
	console    = "/dev/ttyAMA0"
	outputSize = 64 << 10
)

type Settings struct {
	Token   string   `json:"token"`
	Argv    []string `json:"argv"`
	Timeout int      `json:"timeout_s"`
	Probe   bool     `json:"probe"`
}

type Result struct {
	Token  string          `json:"token"`
	Code   int             `json:"code"`
	Status string          `json:"status"`
	Output string          `json:"output"`
	Probe  map[string]bool `json:"probe,omitempty"`
}

func main() {
	switch {
	case os.Getpid() == 1:
		result := boot()
		report(result)
		syscall.Reboot(syscall.LINUX_REBOOT_CMD_POWER_OFF)
	case len(os.Args) > 1 && os.Args[1] == "--probe":
		probeAsProgram()
	default:
		os.Exit(ask(os.Args[1:]))
	}
}

func must(err error) {
	if err != nil {
		panic(err)
	}
}

// report writes one line. The token shows the host that it came from here.
func report(result Result) {
	line, _ := json.Marshal(result)
	if file, err := os.OpenFile(console, os.O_WRONLY, 0); err == nil {
		fmt.Fprintf(file, "\nCHARTER %s\n", line)
		file.Close()
	}
}

func boot() (result Result) {
	var given Settings
	defer func() {
		if problem := recover(); problem != nil {
			result = Result{Token: given.Token, Status: "unavailable", Output: fmt.Sprint(problem)}
		}
	}()
	prepare()
	data, err := os.ReadFile(settings)
	must(err)
	must(json.Unmarshal(data, &given))
	must(os.RemoveAll("/charter"))
	listener, err := net.Listen("unix", broker)
	must(err)
	must(os.Chown(broker, judge, judge))
	must(os.Chmod(broker, 0o600))
	go serve(listener.(*net.UnixListener))
	if given.Probe {
		return Result{Token: given.Token, Status: "exited", Probe: probe()}
	}
	result = run(given)
	result.Token = given.Token
	return result
}

func prepare() {
	must(os.Chmod("/", 0o755)) // The boot image leaves it open to everyone.
	for _, folder := range []string{"/dev", "/proc", "/run", "/tmp"} {
		must(os.MkdirAll(folder, 0o755))
	}
	device := func(name string, major, minor int, mode uint32) {
		path := "/dev/" + name
		os.Remove(path)
		must(syscall.Mknod(path, syscall.S_IFCHR|mode, major<<8|minor))
		must(os.Chmod(path, os.FileMode(mode)))
	}
	device("null", 1, 3, 0o666)
	device("zero", 1, 5, 0o666)
	device("random", 1, 8, 0o444)
	device("urandom", 1, 9, 0o444)
	device("ttyAMA0", 204, 64, 0o600)
	os.Chmod("/dev/console", 0o600)
	// Users see only their own processes.
	must(syscall.Mount("proc", "/proc", "proc", syscall.MS_NOSUID|syscall.MS_NODEV|syscall.MS_NOEXEC, "hidepid=2"))
	for path, user := range map[string]int{"/tmp/judge": judge, "/tmp/program": program, "/run/judge": judge} {
		must(os.Mkdir(path, 0o700))
		must(os.Chown(path, user, user))
	}
	own, err := os.ReadFile("/init")
	must(err)
	must(os.WriteFile(runner, own, 0o755))
	loopbackUp()
}

func loopbackUp() {
	socket, err := syscall.Socket(syscall.AF_INET, syscall.SOCK_DGRAM, 0)
	must(err)
	defer syscall.Close(socket)
	var request [40]byte
	copy(request[:], "lo")
	request[16] = syscall.IFF_UP
	_, _, code := syscall.Syscall(syscall.SYS_IOCTL, uintptr(socket), syscall.SIOCSIFFLAGS,
		uintptr(unsafe.Pointer(&request)))
	if code != 0 {
		panic(code)
	}
}

func command(user int, home string, argv []string) *exec.Cmd {
	result := exec.Command(argv[0], argv[1:]...)
	result.Dir = "/work"
	result.Env = []string{"PATH=/usr/bin:/bin", "HOME=" + home, "TMPDIR=" + home, "LANG=C.UTF-8"}
	if user == judge {
		result.Env = append(result.Env, "CHARTER_RUN="+runner)
	}
	result.SysProcAttr = &syscall.SysProcAttr{
		Setpgid:    true,
		Credential: &syscall.Credential{Uid: uint32(user), Gid: uint32(user)},
	}
	return result
}

func exitCode(err error) int {
	var exit *exec.ExitError
	if errors.As(err, &exit) {
		if code := exit.ExitCode(); code >= 0 {
			return code
		}
		return 1 // Stopped by a signal.
	}
	if err != nil {
		return 127
	}
	return 0
}

type limited struct{ bytes.Buffer }

func (l *limited) Write(data []byte) (int, error) {
	if room := outputSize - l.Len(); room > 0 {
		l.Buffer.Write(data[:min(room, len(data))])
	}
	return len(data), nil
}

func run(given Settings) Result {
	reader, writer, err := os.Pipe()
	must(err)
	check := command(judge, "/tmp/judge", given.Argv)
	check.Stdout, check.Stderr = writer, writer
	if err := check.Start(); err != nil {
		return Result{Status: "unavailable", Output: err.Error()}
	}
	writer.Close()
	var output limited
	copied, done := make(chan bool), make(chan error, 1)
	go func() { io.Copy(&output, reader); close(copied) }()
	go func() { done <- check.Wait() }()
	result := Result{Status: "exited"}
	select {
	case err := <-done:
		result.Code = exitCode(err)
	case <-time.After(time.Duration(given.Timeout) * time.Second):
		result.Status = "timed_out"
	}
	// Nothing else needs to live. This also closes the pipe, so its output is complete.
	killAll()
	select {
	case <-copied:
		result.Output = output.String()
	case <-time.After(2 * time.Second):
		result = Result{Status: "unavailable", Output: "processes could not be stopped"}
	}
	return result
}

func killAll() {
	for range [3]int{} {
		syscall.Kill(-1, syscall.SIGKILL) // Everything but this process.
		time.Sleep(10 * time.Millisecond)
	}
}

// serve starts programs for the judge, as the other user, with the caller's own input and output.
func serve(listener *net.UnixListener) {
	for {
		connection, err := listener.AcceptUnix()
		if err != nil {
			return
		}
		go start(connection)
	}
}

func start(connection *net.UnixConn) {
	defer connection.Close()
	data, control := make([]byte, 128<<10), make([]byte, 256)
	size, controlSize, _, _, err := connection.ReadMsgUnix(data, control)
	if err != nil {
		return
	}
	messages, err := syscall.ParseSocketControlMessage(control[:controlSize])
	if err != nil || len(messages) != 1 {
		return
	}
	handles, err := syscall.ParseUnixRights(&messages[0])
	if err != nil {
		return
	}
	var files []*os.File
	for _, handle := range handles {
		file := os.NewFile(uintptr(handle), "passed")
		defer file.Close()
		files = append(files, file)
	}
	var argv []string
	if json.Unmarshal(data[:size], &argv) != nil || len(argv) == 0 || len(files) != 3 {
		return
	}
	target := command(program, "/tmp/program", argv)
	target.Stdin, target.Stdout, target.Stderr = files[0], files[1], files[2]
	if err := target.Start(); err != nil {
		fmt.Fprintln(connection, 127)
		return
	}
	go func() {
		// The runner went away, so its program goes too.
		io.Copy(io.Discard, connection)
		syscall.Kill(-target.Process.Pid, syscall.SIGKILL)
	}()
	fmt.Fprintln(connection, exitCode(target.Wait()))
}

// ask is the judge's side of serve.
func ask(argv []string) int {
	connection, err := net.DialUnix("unix", nil, &net.UnixAddr{Name: broker, Net: "unix"})
	if err != nil {
		fmt.Fprintln(os.Stderr, "charter-run:", err)
		return 126
	}
	data, _ := json.Marshal(argv)
	if _, _, err := connection.WriteMsgUnix(data, syscall.UnixRights(0, 1, 2), nil); err != nil {
		return 126
	}
	code := 126
	fmt.Fscanln(connection, &code)
	return code
}

// probe reports what each user can do. The host refuses the guest unless it is as expected.
func probe() map[string]bool {
	found := map[string]bool{}
	reads := func(user int) bool {
		check := command(user, "/tmp/judge", []string{runner, "--probe"})
		output, _ := check.CombinedOutput()
		for _, word := range strings.Fields(string(output)) {
			if user == program {
				found["program "+word] = true
			} else if word == "read-oracle" {
				return true
			}
		}
		return false
	}
	found["judge read-oracle"] = reads(judge)
	reads(program)
	return found
}

func probeAsProgram() {
	try := func(name string, err error) {
		if err == nil {
			fmt.Println(name)
		}
	}
	_, err := os.ReadFile("/oracle/probe")
	try("read-oracle", err)
	_, err = os.ReadFile("/work/probe")
	try("read-project", err)
	try("change-project", os.WriteFile("/work/probe", nil, 0o644))
	try("change-root", os.WriteFile("/probe", nil, 0o644))
	file, err := os.OpenFile(console, os.O_WRONLY, 0)
	try("open-console", err)
	file.Close()
	others, _ := filepath.Glob("/proc/1/*")
	if len(others) > 0 {
		fmt.Println("see-others")
	}
	interfaces, _ := net.Interfaces()
	for _, each := range interfaces {
		if each.Flags&net.FlagUp != 0 && each.Flags&net.FlagLoopback == 0 {
			fmt.Println("network-interface")
		}
	}
	outside, err := net.DialTimeout("tcp", "192.0.2.1:9", time.Second)
	try("reach-outside", err)
	if err == nil {
		outside.Close()
	}
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err == nil {
		inside, err := net.Dial("tcp", listener.Addr().String())
		try("local-tcp", err)
		if err == nil {
			inside.Close()
		}
	}
}
