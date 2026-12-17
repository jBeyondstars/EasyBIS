// Compare paired DPS samples on the same stationary boss in a single process.
package main

import (
	"encoding/json"
	"fmt"
	"os"
	"runtime"
	"sync"

	"github.com/wowsims/forever/sim"
	"github.com/wowsims/forever/sim/core"
	"github.com/wowsims/forever/sim/core/proto"
	"google.golang.org/protobuf/encoding/protojson"
)

type result struct {
	Damage []float64
	Error  string
}

func measure(raw json.RawMessage) (r result) {
	defer func() {
		if e := recover(); e != nil {
			r.Error = fmt.Sprint(e)
		}
	}()
	req := new(proto.RaidSimRequest)
	if err := protojson.Unmarshal(raw, req); err != nil {
		panic(err)
	}
	out := core.RunRaidSim(req)
	n := int(req.SimOptions.Iterations)
	if out.Error != nil || n < 2 || int(out.IterationsDone) != n || len(out.EncounterMetrics.Targets) != 1 || out.AvgIterationDuration != 180 {
		panic(fmt.Sprintf("invalid raid trial: %v", out.Error))
	}
	r.Damage = out.RaidMetrics.Dps.AllValues
	if len(r.Damage) != n || out.RaidMetrics.Dps.Avg <= 0 {
		panic("invalid DPS samples")
	}
	return
}

func main() {
	sim.RegisterAll()
	var jobs []json.RawMessage
	if err := json.NewDecoder(os.Stdin).Decode(&jobs); err != nil {
		panic(err)
	}
	queue := make(chan int)
	rows := make([]result, len(jobs))
	var wg sync.WaitGroup
	for i := 0; i < runtime.GOMAXPROCS(0); i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for index := range queue {
				rows[index] = measure(jobs[index])
			}
		}()
	}
	for index := range jobs {
		queue <- index
	}
	close(queue)
	wg.Wait()
	if err := json.NewEncoder(os.Stdout).Encode(rows); err != nil {
		panic(err)
	}
}
