<!-- Poster focused layout (240x360) - uses hub_id variable -->
<focusedlayout width="272" condition="String.IsEqual(Window.Property(hub.display.{{ hub_id }}),poster)">
    <control type="group">
        <!-- 5, not 55: compensates for the parent grouplist's posx moving from 55 to 105
             (see script-plex-recommended.xml.tpl) so this item's resting position is unchanged. -->
        <posx>5</posx>
        <!-- Always top-anchored - see hub_itemlayout_poster.xml.tpl's own matching comment for why
             peek-above's crop no longer needs a manual per-type posy override here. -->
        <posy>{{ vscale(52) }}</posy>
        <control type="group">
            <visible>String.IsEmpty(ListItem.Property(is.end)) | !String.IsEmpty(ListItem.Property(is.placeholder))</visible>
            <animation effect="zoom" start="100" end="104" time="100" center="120,{{ vscale(180) }}" reversible="false">Focus</animation>
            <animation effect="zoom" start="104" end="100" time="100" center="120,{{ vscale(180) }}" reversible="false">UnFocus</animation>
            <posx>0</posx>
            <posy>0</posy>
            <!-- Not gated on Control.HasFocus, as the square and 16:9 layouts' aren't: this layout
                 draws the selected tile of every row, focused or not, and a gate left from when only
                 the focused tile had a shadow (72f5cc1a) took it off the first tile of the row below
                 and of every row while the sidebar had focus. The ring (below) stays gated. -->
            {% include "includes/poster_card.xml.tpl" with art_note=True & progress_note="hub_focused" %}
            {% include "includes/poster_focus_ring.xml.tpl" with ring_focus_id=hub_id %}
        </control>
    </control>
</focusedlayout>