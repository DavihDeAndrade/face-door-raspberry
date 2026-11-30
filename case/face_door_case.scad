// Face door: 3D printable case
//
// Holds a Raspberry Pi Zero 2 W plugged behind a 3.5" SPI LCD (ILI9486 + ADS7846 touch,
// Pi 3 HAT size, the "piscreen" overlay). The Intelbras USB webcam sits on the flat top
// (its own monitor clip, or a 1/4" tripod screw through the top wall).
//
//   front  : face-down print, no supports. Bezel, walls, LCD stops, screw bosses.
//   back   : flat print, outer face down. Posts that press the Pi Zero and the LCD forward,
//            vents, wall keyholes. 4 x M3 x 10 self-tapping screws close the case.
//   testfit: first 3.5 mm of the front, to check the LCD fit and window in ~25 min.
//
// Front view coordinates: x right, y up, z from the front face into the case.
// "LCD coordinates" are measured on the LCD board from its bottom-left corner,
// seen from the screen side with the 40-pin header at the top.
//
// Render one part:  openscad -D 'part="front"' -o front.stl face_door_case.scad

/* [Part] */
part = "assembly"; // [assembly, front, back, testfit, print]

/* [LCD board: measure yours] */
lcd_pcb = [85.6, 56.0];          // board outline
lcd_pcb_t = 1.6;                 // board thickness
lcd_glass_h = 4.5;               // board front face -> touch surface
lcd_aa = [73.4, 49.0];           // visible (active) area of the display
lcd_aa_center = [42.8, 28.0];    // centre of the active area, LCD coordinates
lcd_holes = [[3.5, 3.5], [61.5, 3.5], [3.5, 52.5], [61.5, 52.5]]; // Pi 3 pattern

/* [Raspberry Pi Zero 2 W] */
zero = [65, 30];
zero_t = 1.2;
header_gap = 11;                 // LCD board back -> Zero top face (female 8.5 + male spacer 2.5)
zero_holes = [[3.5, 3.5], [61.5, 3.5], [3.5, 26.5], [61.5, 26.5]];
zero_power_x = 54.0;             // PWR micro-USB, from the Zero's left edge
zero_usb_x = 41.4;               // USB (OTG) micro-USB
zero_sd_y = 16.9;                // micro-SD slot centre, left edge
pin_clear = 2.5;                 // Zero back -> back cover (header solder joints)

/* [Case] */
wall = 2.2;
top_wall = 3.0;
front_t = 2.0;                   // bezel thickness
back_t = 3.0;
clr = 0.3;                       // gap around the LCD board
chin = 38;                       // room under the LCD for the OTG adapter and the plugs
band = 7;                        // room above the LCD for the top screws
corner_r = 4;
edge_chamfer = 0.8;
window_margin = 1.0;             // window larger than the active area, per side
window_chamfer = 1.2;
boss_d = 6.5;
screw_pilot = 2.5;               // M3 self-tapping into PLA/PETG
screw_clear = 3.4;
screw_head = 6.0;
cable_w = 6;                     // cable slots (power at the bottom, camera at the top)
cable_slot_h = 12;
tripod_hole = true;              // 1/4" hole in the top wall for the webcam
keyholes = true;                 // wall mounting from the back
lcd_posts = true;                // back posts that also press the LCD's two lower holes

$fn = 48;

// ---------- derived ----------
W = lcd_pcb.x + 2 * (wall + clr);
H = wall + chin + lcd_pcb.y + clr + band + top_wall;
pcb0 = [wall + clr, wall + chin];                  // LCD board bottom-left, case coordinates
zero0 = pcb0 + [0, lcd_pcb.y - zero.y];            // the Zero hangs on the header, top-left aligned
cav_top = H - top_wall;
z_pcb_front = front_t + lcd_glass_h;
z_pcb_back = z_pcb_front + lcd_pcb_t;
z_zero_top = z_pcb_back + header_gap;
z_zero_back = z_zero_top + zero_t;
D = z_zero_back + pin_clear;                        // front shell depth
top_y = cav_top - boss_d / 2;
screws = [[wall + boss_d / 2 - 0.05, wall + boss_d / 2 - 0.05],
          [W - wall - boss_d / 2 + 0.05, wall + boss_d / 2 - 0.05],
          [W * 0.25, top_y], [W * 0.75, top_y]];
power_x = zero0.x + zero_power_x;
camera_x = pcb0.x + 76;                             // right side, beside the Zero
keyhole_pos = [[16, wall + 20], [W - 16, wall + 20]];

echo(str("outer size ", W, " x ", H, " x ", D + back_t, " mm"));

// ---------- helpers ----------
module outline(inset = 0) {
    offset(r = corner_r - inset) offset(delta = -corner_r) square([W, H]);
}

module rounded_rect(size, r) {
    offset(r = r) offset(delta = -r) square(size);
}

module slot_y(x, y0, y1, z0, z1, w) {            // slot through a wall along y, open towards +z
    hull() {
        translate([x, y0, z0 + w / 2]) rotate([-90, 0, 0]) cylinder(d = w, h = y1 - y0);
        translate([x - w / 2, y0, z1]) cube([w, y1 - y0, 0.01]);
    }
}

// ---------- front shell ----------
module bosses2d() {
    for (s = screws) hull() {
        translate(s) circle(d = boss_d);
        if (s.y > H / 2) translate([s.x - boss_d / 2, cav_top - 0.01]) square([boss_d, 0.02]);
        else translate([s.x < W / 2 ? wall - 0.01 : s.x, wall - 0.01])
            square([abs(s.x - (s.x < W / 2 ? wall : W - wall)) + 0.01, s.y - wall + 0.01]);
    }
}

module front() {
    difference() {
        union() {
            difference() {
                hull() {
                    linear_extrude(0.01) outline(edge_chamfer);
                    translate([0, 0, edge_chamfer]) linear_extrude(D - edge_chamfer) outline();
                }
                translate([0, 0, front_t]) linear_extrude(D) intersection() {
                    outline(wall);
                    translate([0, wall]) square([W, cav_top - wall]);
                }
            }
            linear_extrude(D) bosses2d();
            // stops under the LCD board's bottom edge (the top bosses stop its top edge)
            for (x = [pcb0.x + 6, pcb0.x + lcd_pcb.x - 14])
                translate([x, pcb0.y - 2.2, 0]) cube([8, 2.2 - clr, z_pcb_back]);
        }
        // display window, chamfered towards the face
        translate(concat(pcb0 + lcd_aa_center, -0.01)) hull() {
            linear_extrude(0.01) centred_rect(lcd_aa + [2, 2] * (window_margin + window_chamfer), 1);
            translate([0, 0, window_chamfer]) linear_extrude(front_t)
                centred_rect(lcd_aa + [2, 2] * window_margin, 0.5);
        }
        // screw pilots
        for (s = screws) translate(concat(s, front_t + 1)) cylinder(d = screw_pilot, h = D);
        // power cable, bottom wall
        slot_y(power_x, -1, wall + 1, D - cable_slot_h, D + 1, cable_w);
        // camera cable, top wall
        slot_y(camera_x, cav_top - 1, H + 1, D - cable_slot_h, D + 1, cable_w);
        // micro-SD access, left wall (open to the back edge)
        translate([-1, zero0.y + zero_sd_y - 7, z_zero_top - 4]) cube([wall + 2, 14, D]);
        // 1/4" tripod screw for the webcam
        if (tripod_hole)
            translate([W / 2, cav_top - 1, D / 2]) rotate([-90, 0, 0]) cylinder(d = 6.6, h = top_wall + 2);
    }
}

// the display window rectangles are centred
module centred_rect(size, r) translate(-size / 2) rounded_rect(size, r);

// ---------- back cover (modelled in case coordinates, z = D .. D + back_t) ----------
module keyhole2d() {
    circle(d = 8.5);
    translate([-2.1, 0]) square([4.2, 9]);
    translate([0, 9]) circle(d = 4.2);
}

module back() {
    difference() {
        union() {
            translate([0, 0, D]) hull() {
                linear_extrude(back_t - edge_chamfer) outline();
                linear_extrude(back_t) outline(edge_chamfer);
            }
            // posts pressing the Pi Zero (pins locate it in its mounting holes)
            for (h = zero_holes) translate(concat(zero0 + h, z_zero_back)) {
                cylinder(d = 5, h = D - z_zero_back + 0.01);
                translate([0, 0, -1]) cylinder(d = 2.3, h = 1.01);
            }
            // posts pressing the LCD board at its two lower holes
            if (lcd_posts) for (h = [lcd_holes[0], lcd_holes[1]]) translate(concat(pcb0 + h, z_pcb_back)) {
                cylinder(d = 4, h = D - z_pcb_back + 0.01);
                translate([0, 0, -1.2]) cylinder(d = 2.3, h = 1.21);
            }
        }
        for (s = screws) translate(concat(s, D - 1)) {
            cylinder(d = screw_clear, h = back_t + 2);
            translate([0, 0, back_t + 1 - 2]) cylinder(d = screw_head + 0.4, h = 3);
        }
        // vents over the Pi Zero
        for (i = [0 : 4]) translate([zero0.x + 12, zero0.y + 6.5 + i * 4.2, D - 1])
            linear_extrude(back_t + 2) rounded_rect([41, 2.2], 1.0);
        // vents low in the chin, so air flows bottom -> Zero -> top
        for (i = [0 : 2]) translate([W / 2 - 15, wall + 5 + i * 4.2, D - 1])
            linear_extrude(back_t + 2) rounded_rect([30, 2.2], 1.0);
        if (keyholes) for (k = keyhole_pos) translate(concat(k, D - 1)) linear_extrude(back_t + 2) keyhole2d();
    }
}

// ---------- dummy parts for the assembly view (not printed) ----------
module dummies() {
    color("dimgray") translate(concat(pcb0, front_t)) cube([lcd_pcb.x, lcd_pcb.y, lcd_glass_h]);
    color("darkgreen") translate(concat(pcb0, z_pcb_front)) cube([lcd_pcb.x, lcd_pcb.y, lcd_pcb_t]);
    color("black") translate(concat(zero0 + [7, zero.y - 5.5], z_pcb_back)) cube([51, 5, header_gap]);
    color("green") translate(concat(zero0, z_zero_top)) cube([zero.x, zero.y, zero_t]);
    color("silver") for (x = [zero_usb_x, zero_power_x])
        translate([zero0.x + x - 4, zero0.y - 1, z_zero_top - 2.6]) cube([8, 5, 2.6]);
}

module testfit() intersection() {
    front();
    translate([-1, -1, -1]) cube([W + 2, H + 2, front_t + 1.5 + 1]);
}

// back cover rotated so its outer face lies on the bed
module back_print() translate([0, H, D + back_t]) rotate([180, 0, 0]) back();

if (part == "front") front();
else if (part == "back") back_print();
else if (part == "testfit") testfit();
else if (part == "print") { front(); translate([W + 10, 0, 0]) back_print(); }
else {  // assembly, exploded a little
    color("white") front();
    dummies();
    color("lightgray") translate([0, 0, 18]) back();
}
