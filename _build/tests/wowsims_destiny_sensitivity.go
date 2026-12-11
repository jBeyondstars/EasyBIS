// Mounted only in the local Destiny sensitivity executable.
package forever

import (
	"math"
	"os"
	"strconv"

	"github.com/wowsims/forever/sim/common/shared"
	"github.com/wowsims/forever/sim/core"
)

func init() {
	raw := os.Getenv("EASYBIS_DESTINY_PPM")
	if raw == "" {
		return
	}
	rate, err := strconv.ParseFloat(raw, 64)
	if err != nil || math.IsNaN(rate) || math.IsInf(rate, 0) || rate <= 0 {
		panic("Invalid Destiny PPM")
	}
	prior := shared.ProcTriggerExtras[647]
	shared.ProcTriggerExtras[647] = func(character *core.Character, trigger *core.ProcTrigger) {
		if prior != nil {
			prior(character, trigger)
		}
		trigger.ProcChance = 0
		trigger.DPM = character.NewDynamicLegacyProcForWeapon(647, rate, 0)
	}
}
