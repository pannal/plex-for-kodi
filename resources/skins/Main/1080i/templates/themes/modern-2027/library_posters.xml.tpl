{% extends "library.xml.tpl" %}
{% block filteropts_grouplist %}
<control type="grouplist" id="600">
    <visible>String.IsEmpty(Window.Property(hide.filteroptions))</visible>
    <visible>!Integer.IsGreater(Container(101).CurrentItem,{% block hide_filter_after_item %}6{% endblock %}) + !Integer.IsGreater(Window.Property(restore.item),{% block hide_filter_after_item %}6{% endblock %}) + String.IsEmpty(Window.Property(no.content)) + !String.IsEmpty(Window.Property(initialized))</visible>
    <animation effect="slide" time="200" end="0,{{ vscale(-115) }}" tween="quadratic" easing="out" condition="[Integer.IsGreater(Container(101).CurrentItem,{% block hide_filter_after_item %}6{% endblock %}) + String.IsEmpty(Window.Property(content.filling))] | Integer.IsGreater(Window.Property(restore.item),{% block hide_filter_after_item %}6{% endblock %})">Conditional</animation>
    {% block filteropts_animation %}
        <animation effect="fade" start="0" end="100" time="200" reversible="true">VisibleChange</animation>
    {% endblock %}
    <!-- Swapped with the buttons row (300): this row now sits where 300 used to (left,
         next to the sidebar), so it needs the same expand-slide the content/scrubber use. -->
    <animation effect="slide" end="220,0" time="200" tween="sine" easing="inout" condition="ControlGroup(9000).HasFocus(0)">Conditional</animation>
    <posx>105</posx>
    <posy>{{ vscale(127.5) }}</posy>
    <width>870</width>
    <height>{{ vscale(65) }}</height>
    <align>left</align>
    <itemgap>0</itemgap>
    <orientation>horizontal</orientation>
    <onleft>9000</onleft>
    <!-- Right into the button row lands on its LEFTMOST button, not on whatever it happened to
         have focused last. Targeting the grouplist (300) by id makes Kodi restore the row's own
         remembered child, which is what you want entering from above or below but not from the
         side - it let a press of right from here land on the rightmost button (Change view).
         Naming a child control by id is how the button row's own <onleft>210</onleft> already
         crosses back into this row, so this is the symmetric form of what that already does.

         Three clauses because the leftmost button is not always 301: Play and Shuffle share one
         visibility condition (disable_playback / collection item type), so when Play is hidden
         Shuffle is too and the leftmost visible button is More, or View when More is hidden as
         well. View carries no visibility condition in this chain, so it is the safe fallback. -->
    <onright condition="Control.IsVisible(301)">301</onright>
    <onright condition="!Control.IsVisible(301) + Control.IsVisible(303)">303</onright>
    {% block filteropts_onright_last %}<onright>304</onright>{% endblock %}
    <ondown>101</ondown>
    <onup condition="Control.IsVisible(320)">320</onup>
    <onup condition="Player.HasAudio + String.IsEmpty(Window(10000).Property(script.plex.theme_playing))">204</onup>
    {% include "includes/filteropts_buttons.xml.tpl" with mode="posters" %}
</control>
{% endblock filteropts_grouplist %}