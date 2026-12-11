// Mounted only in the local Soulrip sensitivity executable.
package forever

import (
	"math"
	"os"
	"strconv"

	"github.com/wowsims/forever/sim/common/shared"
	"github.com/wowsims/forever/sim/core/spelldata"
)

func init() {
	raw := os.Getenv("EASYBIS_SOULRIP_CHANCE")
	if raw == "" {
		return
	}
	rate, err := strconv.ParseFloat(raw, 64)
	if err != nil || math.IsNaN(rate) || rate <= 0 || rate > 1 {
		panic("Invalid Soulrip spell chance")
	}
	shared.NewSpellDataDamageProc(shared.SpellDataProc{
		Name: "Soulrip", ItemID: 278229, TriggerSpellID: 1307315,
		BuffSpellID: 1307288, Rate: spelldata.Chance(rate),
	}, nil)
}
