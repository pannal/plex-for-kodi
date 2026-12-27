        <!-- {{ label }} -->
        <control type="group" id="{{ group_id }}">
            <visible>Integer.IsGreater(Container({{ id }}).NumItems,0) + String.IsEmpty(Window.Property(drawing))</visible>
            <defaultcontrol>{{ id }}</defaultcontrol>
            <width>1920</width>
            <height>{{ vscale(525) }}</height>
            <control type="label">
                <posx>61</posx>
                <posy>0</posy>
                <width>1000</width>
                <height>{{ vscale(80) }}</height>
                <font>font30_title</font>
                <align>left</align>
                <aligny>center</aligny>
                {% if first %}<!-- Matches Episodes'/Seasons' own Related heading style: font30_title, 66000000 shadow, no
                     uppercase (normalized 2026-09-04, on request) - see the Roles label's own comment
                     above. -->{% else %}<!-- Same normalized heading style as Roles/Extras/Related above (2026-09-04, on
                     request) - see the Roles label's own comment. -->{% endif %}
                <textcolor>FFD2CCCE</textcolor>
                <shadowcolor>66000000</shadowcolor>
                <label>$INFO[{{ header }}]</label>
            </control>
            <control type="fixedlist" id="{{ id }}">
                {% if first %}<!-- 53, not 0 (width shrunk to match): same sidebar-clearance clip-line fix as the Roles list above. 105, not 103: this row's own inner padding group is 3px, not 5, so the clip line only needs to close a 2px-smaller gap to reach the same x=113 art position. -->{% else %}<!-- 53, not 0 (width shrunk to match) - see the Related list's own comment above, identical margin math. -->{% endif %}
                <posx>53</posx>
                <posy>{{ vscale(22) }}</posy>
                <width>1867</width>
                <height>{{ vscale(500) }}</height>
                <onup>{{ up }}</onup>
                {% if down %}<ondown>{{ down }}</ondown>{% endif %}
                <!-- noop was a leftover from a template shared with the bidirectional episode carousel:
                     these paginators (RelatedPaginator/CollectionPaginator) always start at offset=0 and
                     never produce a left-boundary marker, so there's no pagination state for noop to
                     protect here - safe to route straight to the sidebar. -->
                <onleft>9000</onleft>
                <onright>noop</onright>
                <scrolltime>200</scrolltime>
                <orientation>horizontal</orientation>
                {% include "includes/hub_row_focus.xml.tpl" with w=1867 & slot=272 & per=6 %}
                {% include "includes/related_hub_cards.xml.tpl" with id=id & markers=first & label2=True %}
            </control>
        </control>
        <!-- /{{ label }} -->
