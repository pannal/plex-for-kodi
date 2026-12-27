<!-- SHARED HUB-ROW RECIPE - every row in this grouplist is built to the same geometry, and so
     are the hub rows on the other three screens (Seasons/Episodes/Pre-play/Artist). Change it
     in all four together, not per row:
         heading label          1000x80 at posy 0, posx = 113 - group 50's own posx
                                (61 here on Seasons/Pre-play/Artist, 53 on Episodes, whose
                                group 50 sits 8px further right) -> absolute x=113 everywhere
         heading -> art         6                           -> art top is always 86
         art -> caption         9
         caption block          60 (two 30px font10 lines, the second one optional)
         caption -> row bottom  10, plus this grouplist's own itemgap 5 = a 15px row gap
         row height             86 + art_h + 9 + 60 + 10  =  art_h + 165
         list posy              22  (= 86 - the itemlayout's own 61 - the inner group's own 3)
         list posx              113 - group 50's own posx - 8 (the item's own 5 + 3 left margin)
         card                   shadow box = art + 24 at (0,0), art inset (3,3),
                                ring = art + 6 at (0,0)
     The card part is the same recipe the home hubs and every library grid already use
     (includes/hub_itemlayout_*.xml.tpl): drop-shadow-directional.png at border=24, a real cast
     shadow with zero alpha along its top and left edge. The circular Roles card is the one that
     can't use a rounded-rect texture, so it fills the identical box with
     role-shadow-directional.png (a disc built to the same measured falloff), plain stretch.
     Rows with no caption slot - Pre-play's Reviews, Artist's Popular Tracks - use
     86 + content height + 10 for their row height instead. -->
