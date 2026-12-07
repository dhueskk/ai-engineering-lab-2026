# DataDoctor demonstration dataset

`demo.csv` contains fictional online-store orders for an accessory priced at
20 currency units. It contains no customer or personal data. Order 0012 models
a plausible bulk purchase. Discount codes and order status illustrate optional
and incomplete operational fields.

## Expected results for independent verification

| Property | Expected value |
|---|---|
| Shape | 13 data rows × 7 columns |
| Identifiers | Text, including `0001` and `0012`; 12 unique order IDs |
| Missing values | 2 in `discount_code` at orders 0002 and 0006, 1 in `status` at order 0012, 0 elsewhere |
| Literal `NA` | 7 populated `discount_code` cells |
| Full-row duplicates | Two rows in one duplicate group (order 0005), one repeat beyond the first row |
| Total `order_value` | 3020, counting all 13 rows |
| IQR for `units` | Q1 = 4, Q3 = 9, IQR = 5, fences = −3.5 and 16.5, one candidate at 80 |
| IQR for `order_value` | Q1 = 80, Q3 = 180, IQR = 100, fences = −70 and 330, one candidate at 1600 |
| IQR for `unit_price` | Q1 = Q3 = 20, IQR = 0, no candidate evaluation |
| Pearson correlation | `units` and `order_value`: +1 on 13 pairs since every order value is 20 times its units |
| Constant column | `unit_price` has undefined Pearson correlation |

The quartiles use linear interpolation over all rows, including the duplicate.
The bulk order is a candidate for review. The source data remains unchanged.
