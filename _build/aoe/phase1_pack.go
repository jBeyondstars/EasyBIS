// Run independent 15-second trials in one process, retaining paired samples.
package main

import (
	"encoding/json"
	"fmt"
	"math"
	"os"
	"runtime"
	"sync"

	"github.com/wowsims/forever/sim"
	"github.com/wowsims/forever/sim/core"
	"github.com/wowsims/forever/sim/core/proto"
	"google.golang.org/protobuf/encoding/protojson"
)

type result struct {
	Damage  []float64
	Schools map[int32]float64
	Casts   map[int32]float64
	Hits    map[int32]int
	White   map[string]float64
	Pet     float64
	Error   string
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
	o := core.RunRaidSim(req)
	n := int(req.SimOptions.Iterations)
	if o.Error != nil || int(o.IterationsDone) != n || n < 2 || o.AvgIterationDuration != 15 || len(o.EncounterMetrics.Targets) != 4 {
		panic(fmt.Sprintf("invalid pack: %v", o.Error))
	}
	r.Damage = o.RaidMetrics.Dps.AllValues
	if len(r.Damage) != n {
		panic("missing samples")
	}
	var total float64
	for i := range r.Damage {
		r.Damage[i] *= 15
		total += r.Damage[i]
	}
	r.Schools = map[int32]float64{}
	r.Casts = map[int32]float64{}
	r.Hits = map[int32]int{}
	r.White = map[string]float64{}
	targets := map[int32]bool{}
	for _, t := range o.EncounterMetrics.Targets {
		targets[t.UnitIndex] = true
	}
	player := o.RaidMetrics.Parties[0].Players[0]
	var sum float64
	for _, u := range append([]*proto.UnitMetrics{player}, player.Pets...) {
		for _, a := range u.Actions {
			hits := 0
			for _, t := range a.Targets {
				if id := a.Id.GetItemId(); id != 0 {
					r.Casts[id] += float64(t.Casts) / float64(n)
				}
				if !targets[t.UnitIndex] || t.Damage <= 0 {
					continue
				}
				hits++
				sum += t.Damage
				r.Schools[int32(a.SpellSchool)] += t.Damage
				if u != player {
					r.Pet += t.Damage
					continue
				}
				hand := ""
				if a.Id.GetOtherId() == proto.OtherAction_OtherActionAttack {
					if a.Id.Tag == 14 {
						hand = "main"
					} else if a.Id.Tag == 15 {
						hand = "off"
					}
				} else if a.Id.GetOtherId() == proto.OtherAction_OtherActionShoot || a.Id.GetSpellId() == 5019 {
					hand = "ranged"
				}
				if hand != "" {
					r.White[hand] += t.Damage / float64(n)
				}
			}
			if id := a.Id.GetSpellId(); id != 0 && hits > r.Hits[id] {
				r.Hits[id] = hits
			}
		}
	}
	if total <= 0 || math.Abs(sum-total) > 0.001*float64(n) {
		panic("pack damage mismatch")
	}
	return
}

func main() {
	sim.RegisterAll()
	var trials []json.RawMessage
	if err := json.NewDecoder(os.Stdin).Decode(&trials); err != nil {
		panic(err)
	}
	queue := make(chan int)
	results := make([]result, len(trials))
	var wg sync.WaitGroup
	for i := 0; i < runtime.GOMAXPROCS(0); i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for index := range queue {
				results[index] = measure(trials[index])
			}
		}()
	}
	for index := range trials {
		queue <- index
	}
	close(queue)
	wg.Wait()
	if err := json.NewEncoder(os.Stdout).Encode(results); err != nil {
		panic(err)
	}
}
