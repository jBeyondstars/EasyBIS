// Mounted only in the local WoWSims sensitivity executable.
package forever

import (
	"math"
	"os"
	"strconv"

	"github.com/wowsims/forever/sim/common/shared"
	"github.com/wowsims/forever/sim/core"
)

func init() {
	registerWeaponScenario("EASYBIS_ROTCLEAVER_PPM", 278217, 1306622, "Rotcleaver")
	registerWeaponScenario("EASYBIS_SKYSHATTER_PPM", 278461, 1307696, "Skyshatter")
}

func registerWeaponScenario(variable string, itemID, spellID int32, name string) {
	raw := os.Getenv(variable)
	if raw == "" {
		return
	}
	ppm, err := strconv.ParseFloat(raw, 64)
	if err != nil || math.IsNaN(ppm) || math.IsInf(ppm, 0) || ppm < 0 {
		panic("Invalid weapon PPM for " + name)
	}
	if ppm == 0 {
		return
	}
	shared.NewSpellDataDamageProc(shared.SpellDataProc{
		Name: name, ItemID: itemID, TriggerSpellID: spellID, BuffSpellID: spellID, IsWeaponProc: true,
		Rate: func(character *core.Character, trigger *core.ProcTrigger) {
			trigger.ProcChance = 0
			trigger.DPM = character.NewDynamicLegacyProcForWeapon(itemID, ppm, 0)
		},
	}, nil)
}
