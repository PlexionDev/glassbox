// U.S. Census Bureau, 2020 to 2024 ACS five-year detailed tables, Pennsylvania.
// Each pair is the published estimate and its 90% margin of error. No pooling,
// interpolation or model adjustment. The statewide row is a separate observation.
// To reproduce, save the seven source files below with their original filenames and run
// PA_ACS_DIR=/path/to/files node --test tests/app/paHousing.test.ts from the repo root.
// The test checks each complete file digest, selects GEO_ID 0400000US42 and
// 0500000US42xxx, then verifies all 476 pairs using the headers specified here.
export const paSources = {
  "rent": {
    "columns": [
      "B25064_E001",
      "B25064_M001"
    ],
    "sha256": "b36e6dc1fcef36b8b307d31b37517b64c80d8b9c70d48c9b1894242860f42eb0",
    "url": "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b25064.dat"
  },
  "rentShare": {
    "columns": [
      "B25071_E001",
      "B25071_M001"
    ],
    "sha256": "ea9d0a3ec7052f58b1dbafb6b9247abf080c50afafcbaa6cb93e7d5b461e9577",
    "url": "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b25071.dat"
  },
  "renters": {
    "columns": [
      "B25003_E003",
      "B25003_M003"
    ],
    "sha256": "68e963e1ed60fcf6b0658579cefc6498b7a9eb780b9f3e87fd1b9775c4d4ac6c",
    "url": "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b25003.dat"
  },
  "severe": {
    "columns": [
      "B25070_E010",
      "B25070_M010"
    ],
    "sha256": "862ccc17d913305d11e6f802ce4518d76b30585ea0b05b251cd8cf21f8661386",
    "url": "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b25070.dat"
  },
  "ownerCost": {
    "columns": [
      "B25088_E002",
      "B25088_M002"
    ],
    "sha256": "bb2dde4a590f54e98ecba3a1e9f7c6f282a20a28a8db6ff5dff9638646b11f34",
    "url": "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b25088.dat"
  },
  "value": {
    "columns": [
      "B25077_E001",
      "B25077_M001"
    ],
    "sha256": "89eb2153764a2330b23959d8bbc29b3a8f3016f087b990f2a8ea0d5096d9a816",
    "url": "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b25077.dat"
  },
  "income": {
    "columns": [
      "B19013_E001",
      "B19013_M001"
    ],
    "sha256": "b25a176b0e6c339b6f3a2a0d3d8446bf06f5f080b4395993ec9a8313efb1c229",
    "url": "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b19013.dat"
  }
} as const;

export type PaMetric = keyof typeof paSources;
export type PaRow = Record<PaMetric, readonly [estimate: number, margin: number]>;
export const paRows: Readonly<Record<string, PaRow>> = {
  "42": { rent: [1209, 5], rentShare: [29.2, 0.2], renters: [1617882, 10181], severe: [372351, 5929], ownerCost: [1762, 6], value: [254500, 767], income: [77971, 342] },
  "42001": { rent: [1115, 39], rentShare: [27.8, 1.2], renters: [8627, 540], severe: [1566, 282], ownerCost: [1780, 40], value: [268500, 6871], income: [84092, 2436] },
  "42003": { rent: [1153, 10], rentShare: [28.3, 0.4], renters: [190128, 2721], severe: [41533, 1566], ownerCost: [1685, 13], value: [227600, 1801], income: [78548, 994] },
  "42005": { rent: [785, 40], rentShare: [26.3, 2.3], renters: [5938, 372], severe: [965, 188], ownerCost: [1240, 40], value: [157300, 4753], income: [65008, 1881] },
  "42007": { rent: [890, 30], rentShare: [26.8, 1.3], renters: [18035, 836], severe: [3207, 370], ownerCost: [1437, 24], value: [190900, 4239], income: [71089, 1561] },
  "42009": { rent: [784, 33], rentShare: [30.0, 2.4], renters: [4435, 340], severe: [847, 191], ownerCost: [1312, 49], value: [179000, 9160], income: [59992, 3266] },
  "42011": { rent: [1181, 20], rentShare: [31.1, 1.4], renters: [46902, 1181], severe: [11310, 767], ownerCost: [1800, 23], value: [257300, 3633], income: [79777, 1206] },
  "42013": { rent: [885, 33], rentShare: [28.8, 1.2], renters: [13979, 614], severe: [2425, 388], ownerCost: [1253, 31], value: [161100, 3077], income: [62382, 1699] },
  "42015": { rent: [901, 29], rentShare: [24.4, 1.2], renters: [6851, 431], severe: [992, 151], ownerCost: [1375, 37], value: [187500, 6366], income: [63675, 2517] },
  "42017": { rent: [1605, 30], rentShare: [29.1, 0.8], renters: [55308, 1482], severe: [13222, 1006], ownerCost: [2436, 26], value: [445700, 3616], income: [114764, 2067] },
  "42019": { rent: [1041, 35], rentShare: [26.4, 1.1], renters: [18640, 870], severe: [3761, 422], ownerCost: [1845, 33], value: [294200, 5907], income: [89843, 2409] },
  "42021": { rent: [739, 19], rentShare: [27.5, 1.3], renters: [13228, 703], severe: [2488, 358], ownerCost: [1199, 23], value: [121000, 2848], income: [58418, 1532] },
  "42023": { rent: [689, 116], rentShare: [27.5, 3.1], renters: [611, 111], severe: [111, 55], ownerCost: [1018, 193], value: [88900, 6194], income: [50573, 6455] },
  "42025": { rent: [994, 42], rentShare: [27.4, 1.9], renters: [6431, 577], severe: [1276, 327], ownerCost: [1535, 62], value: [211400, 6685], income: [67554, 3356] },
  "42027": { rent: [1207, 27], rentShare: [34.4, 1.8], renters: [22546, 803], severe: [7094, 592], ownerCost: [1869, 48], value: [323500, 7308], income: [74291, 2520] },
  "42029": { rent: [1763, 28], rentShare: [29.1, 0.8], renters: [51081, 1458], severe: [11150, 1050], ownerCost: [2660, 27], value: [485600, 4003], income: [127208, 2511] },
  "42031": { rent: [798, 29], rentShare: [27.0, 2.8], renters: [4140, 311], severe: [943, 205], ownerCost: [1210, 28], value: [155700, 4324], income: [62649, 2439] },
  "42033": { rent: [791, 37], rentShare: [24.9, 2.2], renters: [6984, 478], severe: [1370, 287], ownerCost: [1223, 29], value: [137000, 5904], income: [62152, 1988] },
  "42035": { rent: [820, 40], rentShare: [27.6, 1.8], renters: [4272, 333], severe: [751, 186], ownerCost: [1363, 45], value: [175900, 5637], income: [60816, 3611] },
  "42037": { rent: [943, 35], rentShare: [26.9, 1.7], renters: [8037, 485], severe: [1412, 274], ownerCost: [1445, 45], value: [206200, 5897], income: [64644, 2531] },
  "42039": { rent: [802, 31], rentShare: [28.0, 1.5], renters: [8562, 485], severe: [1649, 255], ownerCost: [1210, 30], value: [153200, 3301], income: [60476, 2113] },
  "42041": { rent: [1249, 36], rentShare: [26.7, 0.9], renters: [30505, 1308], severe: [5904, 663], ownerCost: [1802, 25], value: [277600, 4540], income: [87494, 2786] },
  "42043": { rent: [1217, 26], rentShare: [28.1, 0.9], renters: [44802, 1118], severe: [9651, 923], ownerCost: [1660, 33], value: [236400, 3814], income: [76242, 1935] },
  "42045": { rent: [1372, 22], rentShare: [32.7, 0.8], renters: [65930, 1885], severe: [19361, 1223], ownerCost: [2222, 26], value: [332200, 4050], income: [89546, 1375] },
  "42047": { rent: [719, 66], rentShare: [27.9, 2.5], renters: [2725, 286], severe: [449, 132], ownerCost: [1139, 46], value: [133600, 7119], income: [66380, 3352] },
  "42049": { rent: [904, 20], rentShare: [29.6, 1.1], renters: [35311, 1156], severe: [8872, 697], ownerCost: [1393, 25], value: [177000, 4034], income: [63354, 1812] },
  "42051": { rent: [793, 18], rentShare: [27.1, 1.9], renters: [15235, 696], severe: [2894, 388], ownerCost: [1239, 26], value: [143200, 5445], income: [58236, 2045] },
  "42053": { rent: [817, 42], rentShare: [24.9, 2.6], renters: [416, 68], severe: [20, 11], ownerCost: [1009, 93], value: [115300, 8976], income: [52191, 3237] },
  "42055": { rent: [1093, 32], rentShare: [26.3, 1.4], renters: [16819, 979], severe: [2841, 443], ownerCost: [1662, 28], value: [249800, 5492], income: [77003, 2046] },
  "42057": { rent: [809, 36], rentShare: [20.7, 3.2], renters: [1419, 124], severe: [181, 49], ownerCost: [1445, 39], value: [208500, 7342], income: [65836, 2460] },
  "42059": { rent: [789, 55], rentShare: [26.0, 2.3], renters: [3274, 329], severe: [368, 132], ownerCost: [1267, 70], value: [153900, 8195], income: [68041, 4317] },
  "42061": { rent: [810, 43], rentShare: [25.8, 2.0], renters: [3399, 245], severe: [557, 129], ownerCost: [1336, 37], value: [183200, 9133], income: [65557, 2012] },
  "42063": { rent: [800, 31], rentShare: [29.7, 1.9], renters: [9052, 658], severe: [1996, 373], ownerCost: [1266, 42], value: [152800, 4162], income: [60208, 2473] },
  "42065": { rent: [750, 39], rentShare: [27.3, 1.9], renters: [4602, 319], severe: [774, 168], ownerCost: [1119, 27], value: [139700, 6702], income: [58686, 2154] },
  "42067": { rent: [756, 35], rentShare: [21.0, 1.7], renters: [2364, 197], severe: [204, 69], ownerCost: [1402, 62], value: [217000, 8293], income: [66318, 2017] },
  "42069": { rent: [1007, 25], rentShare: [29.2, 1.1], renters: [30519, 1082], severe: [7087, 566], ownerCost: [1539, 35], value: [201800, 3927], income: [66223, 1519] },
  "42071": { rent: [1357, 20], rentShare: [28.5, 0.8], renters: [64198, 1829], severe: [13569, 981], ownerCost: [1818, 20], value: [301100, 4176], income: [86959, 1323] },
  "42073": { rent: [831, 42], rentShare: [30.4, 1.5], renters: [8742, 467], severe: [1788, 316], ownerCost: [1290, 34], value: [147200, 6024], income: [61931, 2883] },
  "42075": { rent: [1110, 33], rentShare: [28.7, 1.6], renters: [16293, 788], severe: [3234, 524], ownerCost: [1630, 35], value: [242000, 5362], income: [78425, 2044] },
  "42077": { rent: [1383, 27], rentShare: [32.5, 1.0], renters: [49711, 1270], severe: [13206, 885], ownerCost: [1885, 27], value: [300400, 5846], income: [80079, 1728] },
  "42079": { rent: [1004, 25], rentShare: [28.6, 0.8], renters: [43490, 1262], severe: [10506, 853], ownerCost: [1475, 25], value: [174100, 3161], income: [63691, 1684] },
  "42081": { rent: [913, 25], rentShare: [29.1, 1.2], renters: [14486, 751], severe: [3114, 420], ownerCost: [1504, 35], value: [202200, 5768], income: [63917, 2280] },
  "42083": { rent: [809, 28], rentShare: [26.9, 2.1], renters: [3609, 264], severe: [604, 174], ownerCost: [1146, 42], value: [104500, 4707], income: [62905, 3125] },
  "42085": { rent: [843, 35], rentShare: [28.3, 1.3], renters: [12845, 625], severe: [2517, 382], ownerCost: [1266, 32], value: [164000, 3160], income: [59976, 1687] },
  "42087": { rent: [822, 47], rentShare: [24.9, 2.8], renters: [5344, 394], severe: [834, 183], ownerCost: [1225, 35], value: [156700, 4766], income: [63953, 3171] },
  "42089": { rent: [1393, 42], rentShare: [34.0, 2.7], renters: [12101, 966], severe: [3486, 584], ownerCost: [1853, 37], value: [267600, 6401], income: [83565, 2142] },
  "42091": { rent: [1683, 19], rentShare: [29.6, 0.6], renters: [96010, 2096], severe: [22427, 1173], ownerCost: [2441, 22], value: [436700, 2838], income: [113915, 1905] },
  "42093": { rent: [1142, 72], rentShare: [25.8, 2.9], renters: [2477, 258], severe: [383, 130], ownerCost: [1723, 113], value: [248100, 12746], income: [76976, 5786] },
  "42095": { rent: [1395, 31], rentShare: [30.0, 1.2], renters: [35423, 1100], severe: [7429, 758], ownerCost: [1957, 27], value: [308600, 5192], income: [89184, 2135] },
  "42097": { rent: [806, 37], rentShare: [26.5, 1.8], renters: [9292, 597], severe: [1749, 323], ownerCost: [1300, 41], value: [162400, 5611], income: [60583, 1488] },
  "42099": { rent: [874, 36], rentShare: [26.9, 2.6], renters: [3325, 287], severe: [415, 104], ownerCost: [1637, 47], value: [236400, 6133], income: [79444, 2718] },
  "42101": { rent: [1397, 14], rentShare: [31.4, 0.7], renters: [327523, 4547], severe: [90159, 3348], ownerCost: [1620, 20], value: [243100, 2641], income: [61953, 919] },
  "42103": { rent: [1378, 84], rentShare: [30.3, 4.9], renters: [3146, 344], severe: [921, 244], ownerCost: [1763, 66], value: [272600, 7781], income: [81323, 4306] },
  "42105": { rent: [809, 50], rentShare: [25.8, 2.9], renters: [1421, 155], severe: [169, 54], ownerCost: [1209, 45], value: [153100, 6434], income: [59020, 4562] },
  "42107": { rent: [876, 24], rentShare: [26.5, 1.5], renters: [13863, 769], severe: [2429, 359], ownerCost: [1361, 27], value: [153000, 3473], income: [68313, 1387] },
  "42109": { rent: [929, 56], rentShare: [26.3, 2.4], renters: [3565, 282], severe: [539, 135], ownerCost: [1421, 52], value: [215300, 6119], income: [66876, 2148] },
  "42111": { rent: [753, 35], rentShare: [25.9, 1.6], renters: [5750, 374], severe: [971, 182], ownerCost: [1268, 35], value: [150600, 5309], income: [61446, 1812] },
  "42113": { rent: [775, 27], rentShare: [22.7, 3.3], renters: [384, 57], severe: [32, 14], ownerCost: [1469, 127], value: [197100, 13363], income: [69764, 5111] },
  "42115": { rent: [933, 35], rentShare: [27.2, 2.2], renters: [3340, 212], severe: [672, 126], ownerCost: [1466, 34], value: [216400, 6105], income: [68487, 2246] },
  "42117": { rent: [863, 36], rentShare: [27.9, 2.5], renters: [3776, 244], severe: [578, 102], ownerCost: [1425, 46], value: [181100, 8125], income: [64899, 2262] },
  "42119": { rent: [974, 47], rentShare: [28.7, 3.6], renters: [4026, 405], severe: [666, 216], ownerCost: [1625, 72], value: [240100, 8080], income: [76404, 4078] },
  "42121": { rent: [795, 26], rentShare: [28.6, 3.5], renters: [5287, 336], severe: [944, 188], ownerCost: [1149, 33], value: [119800, 3729], income: [61522, 2262] },
  "42123": { rent: [755, 31], rentShare: [23.8, 1.3], renters: [3310, 294], severe: [449, 130], ownerCost: [1171, 30], value: [127500, 4970], income: [60480, 1951] },
  "42125": { rent: [949, 25], rentShare: [25.1, 1.5], renters: [21152, 965], severe: [3554, 534], ownerCost: [1618, 31], value: [228500, 4629], income: [78958, 2272] },
  "42127": { rent: [1038, 51], rentShare: [31.8, 6.1], renters: [4066, 355], severe: [1002, 274], ownerCost: [1652, 46], value: [242100, 7213], income: [62381, 3372] },
  "42129": { rent: [879, 20], rentShare: [26.8, 0.6], renters: [33451, 1256], severe: [5951, 589], ownerCost: [1452, 19], value: [203500, 2976], income: [74109, 1340] },
  "42131": { rent: [943, 38], rentShare: [24.1, 2.0], renters: [2410, 228], severe: [382, 88], ownerCost: [1525, 48], value: [215400, 5689], income: [72460, 2965] },
  "42133": { rent: [1193, 24], rentShare: [29.1, 0.9], renters: [42959, 1345], severe: [8441, 782], ownerCost: [1765, 27], value: [248600, 2723], income: [84829, 1522] },
};

export function paCounty(fips: string): PaRow | undefined {
  return /^42[0-9]{3}$/.test(fips) ? paRows[fips] : undefined;
}

export function paDisplay(metric: PaMetric, pair: PaRow[PaMetric]): [string, string] {
  const [estimate, margin] = pair;
  if (metric === "rentShare") return [estimate.toFixed(1) + "%", margin.toFixed(1) + " pts"];
  const prefix = metric === "renters" || metric === "severe" ? "" : "$";
  return [prefix + estimate.toLocaleString("en-US"), prefix + margin.toLocaleString("en-US")];
}
