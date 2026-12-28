# Commuter belt towns covered so far, with the postcode districts taken for each.
# Chosen as the larger, well-known commuter towns outside Greater London with a direct train to a London terminus.
# Every district is checked against Postcodes.io by build_commuter.py before use; a wrong code stops the build.
TOWNS = {
    "Reading": "RG1 RG2 RG4 RG5 RG6 RG30 RG31", "Wokingham": "RG40 RG41", "Bracknell": "RG12 RG42",
    "Basingstoke": "RG21 RG22 RG23 RG24", "Slough": "SL1 SL2 SL3", "Windsor": "SL4", "Maidenhead": "SL6",
    "Woking": "GU21 GU22", "Guildford": "GU1 GU2 GU4", "Godalming": "GU7", "Haslemere": "GU27", "Liphook": "GU30",
    "Petersfield": "GU31 GU32", "Farnham": "GU9", "Aldershot": "GU11 GU12", "Farnborough": "GU14", "Fleet": "GU51 GU52",
    "Camberley": "GU15 GU16", "St Albans": "AL1 AL2 AL3 AL4", "Harpenden": "AL5", "Welwyn Garden City": "AL7 AL8",
    "Hatfield": "AL9 AL10", "Watford": "WD17 WD18 WD19 WD24 WD25", "Rickmansworth": "WD3", "Borehamwood": "WD6",
    "Luton": "LU1 LU2 LU3 LU4", "Stevenage": "SG1 SG2", "Hitchin": "SG4 SG5", "Letchworth": "SG6", "Hertford": "SG13 SG14",
    "Hemel Hempstead": "HP1 HP2 HP3", "Berkhamsted": "HP4", "Amersham": "HP6 HP7", "Beaconsfield": "HP9",
    "High Wycombe": "HP11 HP12 HP13", "Aylesbury": "HP19 HP20 HP21", "Milton Keynes": "MK1 MK2 MK3 MK4 MK5 MK6 MK7 MK8 MK9 MK10 MK11 MK12 MK13 MK14 MK15",
    "Chelmsford": "CM1 CM2", "Brentwood": "CM13 CM14 CM15", "Billericay": "CM11 CM12", "Epping": "CM16",
    "Harlow": "CM17 CM18 CM19 CM20", "Bishop's Stortford": "CM23", "Southend-on-Sea": "SS0 SS1 SS2 SS3 SS9",
    "Rayleigh": "SS6", "Benfleet": "SS7", "Basildon": "SS13 SS14 SS15 SS16", "Sevenoaks": "TN13 TN14", "Tonbridge": "TN9 TN10",
    "Tunbridge Wells": "TN1 TN2 TN4", "Dartford": "DA1 DA2", "Gravesend": "DA11 DA12", "Rochester and Chatham": "ME1 ME2 ME4 ME5",
    "Gillingham": "ME7 ME8", "Maidstone": "ME14 ME15 ME16", "Redhill": "RH1", "Reigate": "RH2", "Dorking": "RH4",
    "Crawley": "RH10 RH11", "Horsham": "RH12", "Haywards Heath": "RH16", "East Grinstead": "RH19", "Brighton and Hove": "BN1 BN2 BN3",
    "Cambridge": "CB1 CB2 CB3 CB4 CB5", "Epsom": "KT17 KT18 KT19", "Leatherhead": "KT22", "Walton-on-Thames": "KT12",
    "Weybridge": "KT13", "Esher": "KT10", "Staines": "TW18", "Egham": "TW20", "Winchester": "SO22 SO23", "Oxford": "OX1 OX2 OX3 OX4",
}
