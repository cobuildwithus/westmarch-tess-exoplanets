# Paper findings

Review of https://westmarch.org/reviews/6939ff72b362e496512632c09c2760a8 reports 25 potential issues. The offline check reproduces 2 calculations. Passage lookups retain their signed digests. Scientific conclusions still need review.

## Paper summary

    The paper asked whether computers could identify planets from changes in starlight. The researchers trained five models using one sky survey and applied the best performer to another. They report finding 2,449 likely planets, including 20 at distances where liquid water might be possible.

## Review summary

    The model learned from unconfirmed examples and selected 175 known false alarms. Its success at matching earlier classifications leaves the true number of planets uncertain. The paper also places 15 possible planets around one star despite reporting counts that put them around separate stars.

## Finding 1

    The model learned from candidates described as confirmed planets
    The positive training label identifies candidates, including unconfirmed objects. Nearly half of 9,178 entries were positive, although only 2,778 planets were confirmed. The reported accuracy therefore measures agreement with catalog classifications and cannot establish equivalent accuracy at identifying real planets.
    Paragraphs 28, 29, 3, 1, 37, 39

## Finding 2

    The 2,449 high-confidence selections include 175 known false alarms
    The model rejected 384 of 559 known false alarms, leaving 175 among its selections. Only 361 of the 536 selections with either validation label were confirmed, giving 67.4% precision. The remaining selections lack this check, so the full count cannot be treated as established planets.
    Paragraphs 53, 52, 51, 60, 1

## Finding 3

    Fifteen habitable-zone candidates are incorrectly placed in one system
    The abstract puts 15 additional candidates in a single system. The results count 20 candidates around 20 host stars and describe five separate systems with multiple planets. Those counts leave 15 candidates around 15 other stars.
    Paragraphs 70, 67, 68, 1

## Finding 4

    The reported cross-validation score comes from one fixed split
    The abstract describes 83.9% accuracy as a cross-validation result. The methods and results tie that score to a fixed 80% training and 20% testing split shared by all models. This measures performance on one split and provides no measure of variation across different splits.
    Paragraphs 30, 37, 39, 1

## Finding 5

    The recovery rate is extended beyond the planets actually tested
    The 86% recovery rate covers 418 confirmed entries among 3,987 objects with complete features. The original catalog contains 7,358 entries, and the paper separately recognizes a known-planet category. This calculation cannot establish recovery of all previously confirmed planets across the survey.
    Paragraphs 52, 51, 47, 50, 72, 1, 82

## Finding 6

    Orbital distances do not establish stable liquid water
    The calculation compares orbital size with climate boundaries for an Earth-like planet. Only four of the 20 candidates fall below the paper's proposed size threshold for rocky planets. The authors acknowledge likely gaseous planets and uncertain atmospheres. These results cannot establish the abstract's strong claim about water stability.
    Paragraphs 66, 67, 68, 63, 64, 69, 1

## Finding 7

    The fraction of the original survey available for prediction is overstated
    The final 3,987 objects represent 54.2% of the original 7,358, rather than the reported 62.9%. The latter approximately matches the fraction of the intermediate 6,330 objects. The discussion consequently understates how much of the original catalog was excluded.
    Paragraphs 77, 47, 50, 51

## Finding 8

    The number of recovered confirmed planets changes from 358 to 361
    The abstract reports 358 recoveries among 418 planets, while the results report 361. Both round to 86%, but only 361 combined with 384 correct rejections gives the reported overall accuracy of 76.3%. Using 358 gives 75.9%.
    Paragraphs 52, 1, 53, 54

## Finding 9

    The validation group cannot consist entirely of model selections
    The description places the 977 checked objects among the 2,449 selected candidates. Yet 384 correct rejections and 57 missed planets belong to those 977 objects. Only 536 were selected. The reported accuracy necessarily covers both selected and rejected objects.
    Paragraphs 51, 52, 53, 54

## Finding 10

    The multiple-planet comparison changes its underlying sample
    The population analysis defines a group of 2,514 objects combining previously established planets with selected candidates. The 15.1% multiple-planet figure is then described as covering all model predictions. The 2,449 positive predictions include known false alarms and omit 57 confirmed planets, so these populations are different.
    Paragraphs 72, 75, 51, 52, 53

## Finding 11

    Candidate entries are counted as distinct host stars
    The paper describes 9,564 entries as 9,564 stars. Among 4,502 candidates, 60.4% are in single-planet systems, representing 79.2% of hosts. This implies about 3,433 distinct hosts in that subset. Even treating every remaining entry as a separate star gives only about 8,495 stars overall.
    Paragraphs 26, 75, 72, 24

## Finding 12

    The metallicity comparison cannot establish planet occurrence rates
    The analysis compares candidates with false alarms among stars already selected for apparent transits. It does not measure the fraction of all surveyed stars hosting planets at each metallicity. A useful classification feature can distinguish these groups without establishing the claimed relationship with planet formation.
    Paragraphs 27, 46, 28, 26, 58

## Finding 13

    The stated reasons for selecting eight follow-up targets change
    The results introduce eight targets in addition to the 20 habitable-zone hosts and describe selection by short orbital period, proximity and brightness. The conclusion instead says habitable-zone location helped determine the shortlist. These accounts give different reasons for prioritizing the same eight targets.
    Paragraphs 85, 70, 71

## Finding 14

    The winning test score also helped select the model
    The five models were compared on the same test sample, and the reported scores determined the winner. Selecting the highest observed score can favor chance successes. The winning score therefore provides an optimistic estimate of performance after model selection, particularly when the two leading scores differ by only 1.3 percentage points.
    Paragraphs 43, 37, 39, 40, 32

## Finding 15

    The random split allows the same star into training and testing
    The split operates on candidate entries, although many planets share a host and its stellar measurements. Under an 80% random training split, a star with two entries has about a 32% chance of appearing in both groups. The reported test therefore does not isolate performance on previously unseen stars.
    Paragraphs 30, 75, 72, 15

## Finding 16

    The claimed 11% improvement lacks a comparable performance measure
    The paper treats use of the same survey as grounds for claiming a significant improvement over an earlier model. Its own success rates differ sharply between planets and false alarms, so overall accuracy changes with their proportions. The supplied comparison cannot separate a model improvement from differences in the objects evaluated.
    Paragraphs 54, 52, 53, 51

## Finding 17

    The orbital-period explanation confuses group sizes with success rates
    The paper attributes poorer recognition within the short-period group largely to different period distributions across the surveys. Changing the proportion of short-period objects changes overall accuracy even when each group's success rate stays fixed. The quoted proportions also cover all objects, while the recognition rates cover confirmed planets.
    Paragraphs 57, 56, 76

## Finding 18

    Host-star counts do not isolate survey detection capability
    The paper infers stronger detection capability from the numbers of different stellar types among selected planet hosts. It also finds large differences in their brightness and distance, and uses differently assembled candidate samples. These counts combine the stars observed, selection rules and detection success.
    Paragraphs 73, 74, 72, 50

## Finding 19

    The giant-planet statistic does not isolate the proposed migration process
    The 0.8% figure covers planets selected by size, while the explanation concerns giants on short orbits. The paper also acknowledges that short observing windows can hide companions. The reported fraction cannot distinguish actual companion removal from missed companions or establish which migration process occurred.
    Paragraphs 75, 83

## Finding 20

    The opening discovery totals exceed the two survey catalogs described
    The paper reports 2,778 confirmed planets in the first survey and fewer than 10% validated among 7,358 entries in the second. Together these allow at most 3,513 under those definitions. Even before further exclusions, the corresponding unresolved counts total at most 8,384. The opening figures of over 5,500 and around 10,000 require a broader population.
    Paragraphs 1, 3, 16, 25, 52, 53

## Finding 21

    The claimed sky coverage ratio exceeds the entire sky
    The full sky covers about 41,253 square degrees. With the stated 115-square-degree field, 85% of the sky is about 305 times that field and the entire sky is about 359 times it. A factor of 400 would require 46,000 square degrees.
    Paragraphs 4, 3

## Finding 22

    The fraction rejected is used as evidence of correct rejection
    The reported 38.6% equals all 1,538 predicted nonplanets divided by 3,987 objects. This measures how often the model rejects an object, including missed planets. The separate count of 51 additional correct rejections supports the stated direction, but the overall rejection fraction alone cannot show better identification.
    Paragraphs 61, 60, 51, 52

## Finding 23

    Balanced labels do not establish freedom from labeling bias
    Nearly equal numbers of candidates and false alarms establish class balance. Systematic errors in assigning either label can leave those numbers equal. The inference that the training labels show no obvious bias therefore goes beyond what the reported ratio tests.
    Paragraphs 29, 28

## Finding 24

    Training accuracy is used to choose the neural network training length
    The researchers selected 200 training passes because accuracy on the training examples was highest. A model can improve its fit to those examples while becoming less accurate on new ones. This criterion does not establish that the chosen training length gives the best predictions for unseen objects.
    Paragraphs 34, 32, 35

## Finding 25

    Transit depth alone does not uniquely determine the radius ratio
    The stated inference from brightness loss to radius ratio depends on how much of the planet crosses the stellar disk. A large object grazing the edge can block as much light as a smaller object crossing fully. The distinction matters because estimated radius and transit depth are the two leading classification features.
    Paragraphs 11, 10, 44
