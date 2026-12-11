package core_test

import (
	"reflect"
	"testing"

	"github.com/wowsims/forever/sim/common/forever"
	"github.com/wowsims/forever/sim/core"
	"github.com/wowsims/forever/sim/core/proto"
	gproto "google.golang.org/protobuf/proto"
)

func TestEasyBISLightInTheDarkRatesKeepTheWeapon(t *testing.T) {
	original := core.GetItemByID(280206)
	if original == nil || len(original.ItemEffects) != 1 || original.ItemEffects[0].GetProc().GetPpm() != 1.7 {
		t.Fatal("unexpected original hammer")
	}
	for i, want := range []float64{1.48, 1.70, 1.98} {
		id := int32(901280206 + i*1000000)
		item := core.GetItemByID(id)
		if item == nil || !core.HasItemEffect(id) || len(item.ItemEffects) != 1 || item.ItemEffects[0].GetProc().GetPpm() != want {
			t.Fatalf("missing configured proc for %d", id)
		}
		effect := gproto.CloneOf(item.ItemEffects[0])
		effect.GetProc().ProcRate = &proto.ProcEffect_Ppm{Ppm: 1.7}
		if !gproto.Equal(original.ItemEffects[0], effect) {
			t.Fatalf("%d differs beyond its proc rate", id)
		}
		source, variant := *original, *item
		variant.ID = source.ID
		variant.ItemEffects = nil
		source.ItemEffects = nil
		if !reflect.DeepEqual(source, variant) {
			t.Fatalf("%d changes the weapon's other fields", id)
		}
	}
}

func TestEasyBISNativeRaidGearMatchesTheTooltips(t *testing.T) {
	grips := core.GetItemByID(278239)
	if grips == nil || grips.ScalingOptions[0].Stats[int32(proto.Stat_StatStamina)] != -20 {
		t.Fatal("Grips of Fading Life require -20 Stamina")
	}
	for _, tt := range []struct {
		id    int32
		mob   proto.MobType
		stats map[int32]float64
	}{
		{278668, proto.MobType_MobTypeBeast, map[int32]float64{int32(proto.Stat_StatSpellDamage): 14}},
		{278614, proto.MobType_MobTypeGiant, map[int32]float64{int32(proto.Stat_StatAttackPower): 21, int32(proto.Stat_StatRangedAttackPower): 21}},
	} {
		item := core.GetItemByID(tt.id)
		if item == nil {
			t.Fatalf("missing item %d", tt.id)
		}
		bonuses := item.ScalingOptions[0].MobTypeStats
		if len(bonuses) != 1 || !reflect.DeepEqual(bonuses[0].MobTypes, []proto.MobType{tt.mob}) || !reflect.DeepEqual(bonuses[0].Stats, tt.stats) {
			t.Fatalf("unexpected target-specific bonus for %d: %v", tt.id, bonuses)
		}
	}
}

func TestEasyBISRangedRateVariantsKeepTheWeapons(t *testing.T) {
	forever.RegisterAllProcs()
	for _, tt := range []struct {
		id       int32
		original int32
		ppm      float64
	}{
		{901278219, 278219, 2.16},
		{902278219, 278219, 2.385},
		{903278219, 278219, 2.61},
		{904278219, 278219, 2},
		{904002099, 2099, 4.10},
	} {
		base := core.GetItemByID(tt.original)
		clone := core.GetItemByID(tt.id)
		if base == nil || clone == nil {
			t.Fatalf("missing ranged item %d or its source %d", tt.id, tt.original)
		}
		if len(base.ItemEffects) != 1 || len(clone.ItemEffects) != 1 {
			t.Fatalf("unexpected effects for %d: base %v, variant %v", tt.id, base.ItemEffects, clone.ItemEffects)
		}
		if !core.HasItemEffect(tt.id) || clone.ItemEffects[0].GetProc().GetPpm() != tt.ppm {
			t.Fatalf("ranged variant %d: registered %t; ppm %.14f expected %.14f", tt.id, core.HasItemEffect(tt.id), clone.ItemEffects[0].GetProc().GetPpm(), tt.ppm)
		}
		effect := gproto.CloneOf(clone.ItemEffects[0])
		effect.GetProc().ProcRate = &proto.ProcEffect_Ppm{Ppm: base.ItemEffects[0].GetProc().GetPpm()}
		if !gproto.Equal(base.ItemEffects[0], effect) {
			t.Fatalf("unexpected proc metadata for %d", tt.id)
		}
		original, variant := *base, *clone
		variant.ID = original.ID
		variant.ItemEffects = nil
		original.ItemEffects = nil
		if !reflect.DeepEqual(original, variant) {
			t.Fatalf("ranged weapon %d changes a field other than rate/identity", tt.id)
		}
	}
}
