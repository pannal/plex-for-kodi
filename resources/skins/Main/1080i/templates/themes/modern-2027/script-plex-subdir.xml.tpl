{% extends "default.xml.tpl" %}
{# Bounded grid view for a folder browsed within a section (subDir) - see lib/windows/collection.py's
   BoundedGridWindow/SubDirWindow. Same shape as script-plex-collection.xml.tpl minus the info panel
   (a folder has no comparable metadata to a Collection's summary/childCount/clearLogo) - see
   hashed-orbiting-pizza.md's Phase 4. With no info panel pushing the grid down, this keeps
   script-plex-posters.xml.tpl's own untouched production panel numbers (height/hitrect/itemlayout-
   posy) rather than script-plex-collection.xml.tpl's compressed, 1-row-trigger ones - those were
   specifically compensating for the info panel's vertical cost, which doesn't apply here. Retune
   live if this doesn't hold once tested against a real deep folder tree. #}
{% block header %}
    {% with rail_header = True %}{{ super() }}{% endwith %}
    {% include "includes/sidebar.xml.tpl" %}
{% endblock header %}
{% block content %}
<control type="group" id="50">
    <!-- Slide right while the sidebar rail is expanded (focused), matching every other
         sidebar-opted-in window (Library/Pre-play/Episodes/Collection). -->
    <animation effect="slide" end="220,0" time="200" tween="sine" easing="inout" condition="ControlGroup(9000).HasFocus(0)">Conditional</animation>
    <posx>60</posx>
    <posy>{{ vscale(155) }}</posy>
    <defaultcontrol>101</defaultcontrol>

    <!-- GRID ################################################## -->
    <control type="group" id="100">
        <visible>Integer.IsGreater(Container(101).NumItems,0) + String.IsEmpty(Window.Property(drawing))</visible>
        <defaultcontrol>101</defaultcontrol>
        <posx>-5</posx>
        <posy>0</posy>
        <width>1920</width>
        <height>1080</height>
        {# Lifted from script-plex-posters.xml.tpl's own panel/itemlayout/focusedlayout
           (script-plex-posters.xml.tpl:17-219), same as script-plex-collection.xml.tpl. onup/
           onright to the dropped filter-row/scrubber (600/151) removed - nothing above/right of
           the grid in this template either. #}
        <control type="panel" id="101">
            <hitrect x="0" y="95" w="1780" h="1185" />
            <posx>0</posx>
            <posy>0</posy>
            <width>1800</width>
            <height>{% block panel_height %}1190{% endblock %}</height>
            <onleft>9000</onleft>
            <!-- wraparound=false alone didn't stop top<->bottom wrapping live for the collection
                 grid this is lifted from - 'noop' (this codebase's own established "consume the
                 press, don't move anywhere" idiom, includes/sidebar.xml.tpl:322) is needed too. -->
            <ondown>noop</ondown>
            <onup>noop</onup>
            <scrolltime>200</scrolltime>
            <orientation>vertical</orientation>
            <preloaditems>2</preloaditems>
            <wraparound>false</wraparound>
            {% block grid_layouts %}
            <!-- ITEM LAYOUT ########################################## -->
            <!-- The poster grid's own tile (script-plex-posters.xml.tpl), copied as is on request
                 (2026-09-29): this screen's panel sits where the poster grid's does, and its old
                 tile predated the grid's current poster style (64b44b54). Keep the two in step. -->
            <itemlayout width="272" height="{{ vscale(460) }}">
                <control type="group">
                    <posx>55</posx>
                    <posy>{{ vscale(137) }}</posy>
                    {% include "includes/poster_card.xml.tpl" with captions="includes/poster_card_captions.xml.tpl" & scroll="false" & scroll_sub="false" & progress_note="grid" %}
                </control>
            </itemlayout>

            {% include "includes/poster_grid_focusedlayout.xml.tpl" with notes=True %}
            {% endblock grid_layouts %}
        </control>
    </control>
</control>
{% endblock content %}