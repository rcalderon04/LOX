# -*- coding: utf-8 -*-
"""
Created on Wed Apr  6 16:37:29 2022

@author: AndrewMiller
"""

# Each vessel in the O2 line gets to be its own class
# Containing:
#     Capacity
#     Quantity stored
#     Pumping rate in
#     Pumping rate out
#     Loss rate as f(time)
#     Net mass

# Then instantiate however many instances of each class would be used to build the system
# dewar1.fill(fill_line1.fill_rate())

# Then once set up start running through time to run simulation
# Store info at times and plot or otherwise post-process

#start with just volumes flowing, add pressure checks later



from transitions import Machine
import random
from transitions.extensions import GraphMachine
from functools import partial

# import pyromat as pm
# air = pm.get('ig.air')
# air.gam(T=[300, 400, 500, 600])
# array([1.39990859, 1.39519249, 1.38666408, 1.37575277])

# #PYroMat defaults to kJ, kg, Kelvin, and bar. But, all units are configurable using PYroMat's configuration system.
# #Tlim()    a two-element array with the min,max temperatures 
# o2 = pm.get('ig.O2')
# # T p d cp cv gam e h s mw R s T_h T_s
# test = o2.h(T=[100,125, 150,175, 200,225,250,275, 300])
# test = o2.h(T=range(500),p=0)
# n2 = pm.get('mp.N2')# multiphase
# #pyromat doesn't have multiphase O2


import cantera as ct
import numpy as np

#make function to take in T, P and get dictionary of properties back
#also make one to take current state and mass, add energy, get new state (for constant volume)

#Example script code setup
# tank1 = dewar(T=, P=)
# tank2 = 

# tank2.input = tank1.output

# for t=1:100000
#     tank2.input = tank1.output
    
#     if t = 1000:
#         tank1.fill_from_truck()
        
#     if t > 1200 & < 2000:
#         tank2.take_O2_out_for_patient(500) #L/hour

tank can be filled or discharged by operator
Tank loses to heat leak unless empty
Tank automatically closes intake if full
How to have multiple outputs?


tank1.fill(tank2.discharge(rate))
tank3.fill(tank2.discharge(rate))

tank1.liquid_out(tank2.discharge(rate))
tank3.fill(tank2.discharge(rate))

this breaks the time-running part pretty bad cause have to call each of those every timestep

give each dewar a dictionary of connection, fill/discharge, rate to handle multiple dewars?
only from full to empty
list of connections goes into full dewar, sends oxygen to empty dewars
tank1.inputs = [{dewar2, 100}, {dewar3, 200}]
tank1.outputs = []
tank2.outputs = [{tank1,100}]

tanks = [tank1, tank2, ] #in order of processing step (generally from start of fill chain to end)
events = [[event_time, command], [event_time, command]]
for time = 1:1000:
    for tank in tanks:
        tank.run_accounting()
        if time >= events time: #iterate through all events, could have multiples occuring
            pop event out from list
            execute event
#%%        

#To-do:    
#Check that P source > P sink
#make it with a variable time (to do computations from kg/s to just kg to get continuum amounts)

import cantera as ct
import pandas as pd
import numpy as np
from transitions import Machine
from transitions.extensions import GraphMachine

time_duration = 1

class dewar(object):

#units are kg, L, minutes
#Assumptions:
    # All gas is oxygen (e.g. no air displacement during start of fill)
    # Only liquid leaves a dewar during discharge (at temperature of source dewar)
    # Other than proscribed heat leak, tank is adiabatic
    # All oxygen is saturated liquid/gas state (once above critical point, presume tank is effectively empty)
    # flash losses are accounted as occuring in the higher pressure vessel
    
    #By convention x is the fluid conditions in the tank, y is fluid condition for calculations

    states = ['holding', 'full', 'servicing', 'empty']
    #holding = valves closed, only heat leak applies.
    #servicing = valves open, services heat leak and outputs
    #empty = don't service any outputs or heat leak, but can accept fills
    #full = Service outputs and heat leak, fills will return full amount of request

    #tank initialized by T, P, Q as these are readily measurable IRL
    #T is optional unless Q = 1 (otherwise lives at saturation temperature since some liquid present)

    def __init__(self, name,
                 quality = 0.01, #quality of saturated liquid vapor mix in tank, 1 = all gas 0 = all liquid. Mass ratio (not volume!)
                 capacity = 20, #total tank capacity (L)
                 pressure = 101325.0, #pressure of tank (Pa)
                 temperature = 300, #default to room temperature
                 heat_leak = 200, #watts
                 vent_rate = 0.1, #rate gas can vent (kg/second)
                 vent_open_pressure = ct.one_atm*2, #pressure at which the tank will vent (Pa)
                 vent_close_pressure = ct.one_atm*1.8, #pressure at which the tank will stop venting (hysteresis) (Pa)
                 ):
#need to come up with a way to start a tank without having to worry about inconsistent conditions
        self.name = name
        self.capacity = capacity #volume of vessel for both gas and liquid
        self.vent_rate = vent_rate
        self.vent_open_pressure = vent_open_pressure
        self.vent_close_pressure = vent_close_pressure
        self.vent_state = 'closed'
        self.heat_leak = heat_leak 
        self.pressure = pressure
        self.quality = quality
        self.vented_off = 0 #running counter of mass boiled off liquid through heat leak
        self.flashed_off = 0 #running counter of mass flash losses through liquid discharges
        self.dispensed = 0 #running counter of dispensed mass 
        self.df_cols = ['temperature', 'pressure', 'quality', 'mass', 'dispensed','vented','flashed']  #columns to build list to be turned into dataframe
        self.df_list = [] 

        self.outputs = {} #dictionary of tank name, rate to send gas/liquid out of this tank

        x = ct.Oxygen()
        if self.quality == 1: #we are all gas, and so can be at a higher temperature than T_sat
            x.TPQ = temperature, self.pressure, self.quality
        else:
            x.PQ = self.pressure, self.quality #Pressure and quality at T_sat for that pressure (sat liq/vapor mix)
        self.mass = x.density_mass * self.capacity/1000
        self.density = x.density_mass
        self.temperature = x.T
        self.volume_mass = x.volume_mass #mass_volume (constant if changing tank properties but not allowing inflow/outflow)

        # Initialize the state machine
        self.machine = GraphMachine(model=self, states=dewar.states, initial='servicing') #GraphMachine for making the diagram

        # Add some transitions. We could also define these using a static list of
        # dictionaries, as we did with states above, and then pass the list to
        # the Machine initializer as the transitions= argument.

        # Operator driven commands
        self.machine.add_transition(trigger='service_connections', source=['holding','full','empty'], dest='servicing')
        self.machine.add_transition(trigger='hold', source=['full','servicing','empty'], dest='holding')

        # Conditional driven state changes
        self.machine.add_transition(trigger='check_tank_state', source='servicing', dest='full', conditions=['check_if_full'])
        self.machine.add_transition(trigger='check_tank_state', source=['servicing', 'full'], dest='empty', conditions=['check_if_empty'])
        self.machine.add_transition(trigger='check_tank_state', source='servicing', dest='servicing') #don't change this state
        self.machine.add_transition(trigger='check_tank_state', source='empty', dest='empty') #don't change this state

        self.update_tank_conditions(printout = True)

#Miscellaneous setting functions

    def change_vent_pressure(self, vent_pressure):
        """ what are triple quotes doing """
        self.vent_pressure = vent_pressure #Pa
        
        #maintain these as separate functions for the state machine to check against
    def check_if_full(self):
        if self.mass >= self.capacity*self.density:
            #we are full
            print(self.name + " is full")
            return True
        else:
            return False     
    
    def check_if_empty(self):     
        if self.mass <= 0:
            #we are empty
            self.temperature = 300 #assume we go back to STP conditons
            self.pressure = ct.one_atm
            self.quality = 1.0
            print(self.name + " is empty")
            return True
        else:
            return False
    
    def add_discharge_connection(self, recepient_tank):
        self.output.append(recepient_tank)

    def break_connection(self, tank_to_break=None):
        #search inputs and outputs to break that connection 
        if tank_to_break == None:
            #break all connections
            self.outputs = []
        else:
            self.outputs.pop(tank_to_break, None)
            
    def update_tank_conditions(self, printout = False):
        #print out some info about the initial conditions
        if printout:
            print('Tank ' + self.name + ', capacity ' + str(self.capacity) + ' liters')
            print('Tank state: ' + self.state)
            print('Vent rate ' + str(self.vent_rate) + ' open P ' + str(self.vent_open_pressure) + ' close  ' + str(self.vent_close_pressure) + ' currently ' + self.vent_state)
            print('')
            print('Outputs')
            for output in self.outputs:
                print(output)
            print('')
            print('Pressure          ' + str(self.pressure))
            print('Temperature       ' + str(self.temperature))
            print('Quality           ' + str(self.quality))
            print('Heat leak         ' + str(self.heat_leak))
            print('')
            
        #Thermodynamics accounting
        x = ct.Oxygen()
        #x.TPQ = self.temperature, self.pressure, self.quality
        x.PV = self.pressure, self.volume_mass
        
        self.quality = x.Q
        self.phase_of_matter = x.phase_of_matter
        self.density = x.density_mass #overall density
        #print(self.density)
        self.mass = (self.capacity /1000) * x.density_mass
        self.temperature = x.T
        total_h = x.h
        x.TPQ = self.temperature, self.pressure, 1 #this always works because can have just gas at any T,P combination we see (>T_sat, P_sat because we start at liquid oxygen at one atm)
        gas_density = x.density_mass
        gas_mass = self.mass*self.quality
        gas_volume = (gas_mass/gas_density)*1000
        self.gas_h = x.h
        liq_volume = self.capacity-gas_volume
        liq_mass = self.mass-gas_mass
        liq_density = liq_mass/(liq_volume/1000)
        self.liq_h = total_h - self.gas_h
        
        
        self.liq_mass = liq_mass
        self.liq_volume = liq_volume
        self.liq_density = liq_density
        self.gas_mass = gas_mass
        self.gas_volume = gas_volume
        self.gas_density = gas_density
        
        if printout:
            print('volume gas (L)    ' + str(gas_volume))
            print('volume liquid (L) ' + str(liq_volume))
            print('total volume (L)  ' + str(liq_volume+gas_volume))
            print('')
            print('gas mass          ' + str(gas_mass))
            print('liquid mass       ' + str(liq_mass))
            print('total mass        ' + str(self.mass))
            print('')
            print('mass vented       ' + str(self.vented_off))
            print('mass flashed      ' + str(self.flashed_off))
            print('mass dispensed    ' + str(self.dispensed))
            print('phase of matter   ' + self.phase_of_matter)
            print('')
            print('gas_h             ' + str(self.gas_h))
            print('liq_h             ' + str(self.liq_h))


    def __service_heat_leak(self):
        #print('servicing heat leak')
        #first boil off the liquid to counter heat leak (no mass removed)
        self.__boiloff(self.pressure, self.volume_mass, self.heat_leak)
        # x = ct.Oxygen()
        # x.TPQ =  self.temperature, self.pressure, self.quality #get properties at new state

        #check if we are overpressure, if yes vent
        if self.pressure > self.vent_open_pressure: #open the vent
            self.vent_state = 'open'
        elif self.pressure < self.vent_close_pressure: #open the vent
            self.vent_state = 'closed'
        else:
            pass #hysteresis

        if self.vent_state == 'open':
            vent_loss = self.vent_rate
        else:
            vent_loss = 0

        mass_to_vent = vent_loss * time_duration
        self.vented_off += mass_to_vent
        
        self.__isentropic_discharge(mass_to_vent)
        
    def __isentropic_discharge(self, mass_to_vent):
        x = ct.Oxygen()
        #x.TPQ =  self.temperature, self.pressure, self.quality #get properties at start
        x.PV =  self.pressure, self.volume_mass #get properties at start

        #get starting mass
        start_mass = x.density_mass * (self.capacity/1000) #kg/m^3 * m^3 = kg
        #get ending mass
        end_mass = start_mass - mass_to_vent #kg
        #get ending specific density
        end_volume_mass = (self.capacity/1000)/end_mass #specific volume, m^3/kg
        
        #get end state, isentropic assumption (insulated, short duration blowdown)
        entropy = x.s
        x.SV = entropy, end_volume_mass

        self.pressure = x.P     
        self.volume_mass = x.volume_mass
        self.update_tank_conditions()

    def __service_outputs(self):
        #Basic mechanism is
        #1) make sure the donor has enough supply
        #2) call the receipient tank with recepient_tank.fill()
        #3) That call returns the amount of oxygen the recepient couldn't take (e.g. if too full)
        #4) The donor tank then removes the selected mass from itself
        do_print = False
        
        for output in self.outputs: #get first dictionary from list of dicts that represents outputs from this tank
            recepient_tank = globals()[output['tank_name']]
            if do_print: print('found tank')
            if do_print: print(recepient_tank)
            mass_rate = output['mass_rate']
            fluid_type = output['fluid_type'] #gas or liquid
            if do_print: print(fluid_type)
            if fluid_type == 'gas':
                #for gas, we assume any mass can be converted to gas to release
                if self.mass >= mass_rate: #we have enough mass internally to handle the dispensation
                    leftover = recepient_tank.fill(mass_rate, self.temperature, self.pressure, liq_of_gas = 'gas')
                    self.draw_gas(self.pressure, self.quality, mass_rate - leftover, transfer = True) #remove gas from donor that was successfully sent to recepient
                    
            if fluid_type == 'liquid':
                if do_print: print('*******')

                #first check that we can supply the full amount requested
                x = ct.Oxygen()
                #x.TPQ = self.temperature, self.pressure, self.quality
                x.PV = self.pressure, self.volume_mass
                #compute how much liquid will be flashed off
                flash_loss_fraction = self.__flash_loss(x.P, recepient_tank.vent_open_pressure) #this could be negative if the donor tank's pressure is less than the recepient's vent pressure
                flash_loss_fraction = max(0, flash_loss_fraction) #make 0 if negative (no flash losses if flashed gas remains contained in receiving tank)
                if do_print: print('flash loss fraction ' + str(flash_loss_fraction))
                if do_print: print('P1 ' + str(x.P) + 'P2 ' + str(recepient_tank.vent_open_pressure))
                #now see if we have enough liquid to dispense (we assume that if we have a tank full of gas we can't get liquid out)    
                
                if do_print: print(self.name + ' liquid mass ' + str(self.liq_mass) + ' trying to send ' + str(mass_rate))
                
                #get maximum mass that could be needed from tank
                max_amount_possibly_withdrawn = mass_rate + (mass_rate * flash_loss_fraction)
                
                if self.liq_mass >= max_amount_possibly_withdrawn: #we have enough mass internally to handle the dispensation
                    if do_print: print('enough liquid')
########todo: compute fraction we actually could dispense here if not enough and adjust accordingly
                    leftover, amount_filled = recepient_tank.fill(mass_rate, x.P, x.T, liq_or_gas = 'liq') #leftover is any oxygen that the receiving vessel couldn't store
                    if do_print: print('leftover ' + str(leftover))
                    #get our own flash losses: flash_loss(donor, receiving)
                    draw_mass = amount_filled + amount_filled * flash_loss_fraction
                    if do_print: print('draw mass ' + self.name + str(draw_mass) + '; mass in tank ' + str(self.liq_mass))
                    if do_print: print('mass rate ' + self.name + str(mass_rate))

                    if do_print: print('*******')

                    if do_print: print(self.name + ' draw_liquid amount=' + str(draw_mass))
                    self.draw_liquid(draw_mass, transfer = True) #remove liquid from donor that was successfully sent to recepient
                    

                else:
                    if do_print: print('not enough liquid to dispense')
                    
                #recompute fluid properties for donor (recepient conditions are updated in fill() command)
                self.update_tank_conditions()

    def do_accounting_timestep(self):
        #print('starting accounting timestep: ' + self.state)
        #first update the fluid properties that may have been changed in functions
        self.update_tank_conditions()

        self.check_tank_state() #check if we have changed to full or empty before processing

        #Fill requests into this tank
        if self.state == 'empty':
            pass #wait until some other tank fills us again
            
        elif self.state == 'full':
            self.__service_heat_leak()
            self.__service_outputs()
            
        elif self.state == 'servicing':
            #print("found state")
            self.__service_heat_leak()
            self.__service_outputs()

        elif self.state == 'holding':
            #don't take any services in or out
            pass

        #self.df_cols = ['temperature', 'pressure', 'quality', 'mass', 'dispensed','vented','flashed']  #columns to build list to be turned into dataframe
        self.df_list.append([self.temperature, self.pressure, self.quality, self.mass, self.dispensed, self.vented_off, self.flashed_off])
        
    def draw_gas(self, tank_P, tank_Q, flow_rate_mass, transfer = False):
        #remove gas from this tank
        #transfer indicates if this was a tank filling another tank
        #if transfer = False account for the vented gas as consumption by patients
        #if transfer = True don't record gas as being consumed by patients
        
        x = ct.Oxygen()
        #x.TPQ = self.temperature, self.pressure, self.quality
        x.PV = self.pressure, self.volume_mass
        mass_in_tank = x.density * self.capacity/1000
        mass_in_tank -= flow_rate_mass
        
        if transfer:
            pass
        else:
            self.dispensed += flow_rate_mass
            
        self.__isentropic_discharge(flow_rate_mass) #same function as used for venting
        
        pass
    

        
    def draw_liquid(self, flow_rate_mass, transfer = False):
        do_print = False
        #remove liquid from this tank
        #Note that flash loss isn't presumed here (could be withdrawing to a piping system to serve patients that lives at the tank pressure)
        
        #Assumptions: Temperature of the tank does not change

        #new mass/specific volume
        end_mass = self.mass - flow_rate_mass
        end_v = (self.capacity/1000)/end_mass
        
        if do_print: print('draw_liquid for ' + self.name)
        
        #tank is gaining mass more or less as expected (pressure still funky)
        #tank2 is not losing mass though

        x = ct.Oxygen()

        if (self.liq_mass >= flow_rate_mass):        #check that we have liquid in tank to dispense

            end_v = (self.capacity/1000)/(self.mass - flow_rate_mass)

            x.TD = self.temperature, 1/end_v #assuming T doesn't change as make-up gas is boiled off. Maybe replace with enthalpy calculation to account for this?

            end_mass = x.density_mass * self.capacity/1000 
            if do_print: print('end_mass ' + str(end_mass))
            if do_print: print('sanity check start mass - end mass - dispensed mass = ' + str(self.mass -flow_rate_mass))
            self.pressure = x.P
            self.volume_mass = x.volume_mass
            self.update_tank_conditions()

            if (transfer):
                pass #don't add to dispensation amount
            else:
                self.dispensed += flow_rate_mass
                
        else:
            if do_print: print(self.name + ' dispense failed, no liquid in tank')
            pass
        
        
    def fill(self, donor_mass_flow, donor_P, donor_T, liq_or_gas):        #receive gas from another source (called by donor vessel)
        do_print = False

        if do_print: print('donor mass flow to ' + self.name + ' is ' + str(donor_mass_flow))
        if donor_P < self.pressure:        #check that P_tank < P_source
            if do_print: print("pressure of donor less than recepient")
            if do_print: print("Donor pressure = "+str(donor_P))
            if do_print: print('Receipient pressure = ' + str(self.pressure))
            return donor_mass_flow, 0 #we can't take in flow if donor pressure is < receipient pressure
        
        if self.state == 'full' or self.state == 'holding':
            if do_print: print("recepient state is full or holding")
            return donor_mass_flow, 0  #can't take more in if full or valves are closed
        
        #compute how much mass the recepient can receive before hitting its vent pressure limit
        x = ct.Oxygen()
        y = ct.Oxygen()
        #x.TPQ = self.temperature, self.pressure, self.quality
        x.PV = self.pressure, self.volume_mass
        if do_print: print('starting density ' + str(x.density_mass))
        #get end state, isentropic assumption (insulated, short duration blowdown)
        start_mass = x.density_mass * self.capacity/1000
        if do_print: print('start_mass ' + str(start_mass))
        
        #get properties at maximum fill, liquid at T_sat, vent pressure
        #can't pack in any more mass than liquid at vent pressure (presumes that the pressure is below supercritical fluid)
        y.TPQ = x.T_sat, min(x.critical_pressure, self.vent_open_pressure), 0

        if do_print: print('ending density max' + str(y.density_mass))
        end_mass_max = y.density_mass * self.capacity/1000
        if do_print: print('ending mass max' + str(end_mass_max))

        if end_mass_max > donor_mass_flow:   #if > donor_mass_flow proceed
            if do_print: print('can store full donor mass flow')
            input_mass = donor_mass_flow
            excess_mass = 0
        else: #return the excess that can't fit
            if do_print: print('too much inflow, return excess')
            input_mass = end_mass_max
            excess_mass = donor_mass_flow - end_mass_max

        if do_print: print('input mass ' + str(input_mass))

        #volume is constant
        #no boundary work
        
        start_h = x.enthalpy_mass * start_mass
        if do_print: print('start h ' + str(start_h))
        if liq_or_gas == 'gas':
            y.TPQ = donor_T, donor_P, 1 #only gas incoming
        elif liq_or_gas == 'liquid':
            y.TPQ = donor_T, donor_P, 0 #only liquid incoming
        input_h = y.enthalpy_mass * input_mass
        end_h = (start_h + input_h)/(start_mass + input_mass)
        end_v = (self.capacity/1000)/(start_mass + input_mass)
        
        if do_print: print('end_h ' + str(end_h))
        if do_print: print('end_v ' + str(end_v))
        
        x.VH = end_v, end_h #no energy leaves system, fixed volume

        self.temperature = x.T
        self.pressure = x.P
        self.quality = x.Q
        self.volume_mass = x.volume_mass
        
        self.update_tank_conditions()
        
        if do_print: print('mass after fill ' + str(self.mass))
        
        return excess_mass, input_mass

    def __boiloff(self, tank_P, tank_volume_mass, heat_leak):
        #this is in kJ/kg and kJ
        #compute enthalpy of vaporization at tank conditions
        x = ct.Oxygen()
        x.PV = tank_P, tank_volume_mass
        h_start = x.h
        h_end = h_start + heat_leak
        #print("starting P " + str(x.P) + " T " +str(x.T) + " Q " + str(x.Q))
    
        #compute new tank conditions given change in enthalpy (added heat), constant specific volume (fixed size tank)
        #(VH term)
        x.VH = tank_volume_mass, h_end
        #print("ending   P " + str(x.P) + " T " +str(x.T) + " Q " + str(x.Q))
        
        self.pressure = x.P
        self.volume_mass = x.volume_mass
        self.update_tank_conditions()

    #https://bsiengr.com/wp-content/uploads/2020/11/Flash-Steam.pdf
    def __flash_loss(self,P1, P2):
        y = ct.Oxygen()
    
        # P1 = #Pressure of donor tank
        # P2 = #vent pressure of receiving tank
        
        y.PQ = P1, 0 #presume we have saturated liquid coming in (higher pressure condensate)
        T1 = y.T#incoming fluid temperature
        H_cond = y.h #enthalpy of condensate stream at P1, T1 (in this case, presuming to be sat liquid)
        
        y.PQ = P2, 0
        H_liq_sat = y.h #enthalpy of saturated liquid at P2
        y.PQ = P2, 1
        H_vapor_sat = y.h #enthalpy of saturated vapor at P2
        
        H_vaporization = H_vapor_sat - H_liq_sat #enthalpy of vaporization at P2
        
        y_flash = (H_cond-H_liq_sat)/H_vaporization
        return y_flash

# #build the flash loss graph (for reference)
# losses = []
# pressures = []
# for i in range(20):
#     i = i + 1
#     loss = __flash_loss(ct.one_atm*i, ct.one_atm)
#     losses.append(loss)
#     pressures.append(ct.one_atm*i * 0.145038/1000)
#     print(loss)

#Running the simulation
from pprint import pprint
        
tank = dewar(name="Robin", quality = 0.8, pressure = 101325.0, heat_leak = 1, vent_rate = 0.1)
tank2 = dewar(name="Batman", quality = 0.1, pressure = 151325.0, heat_leak = 1, vent_rate = 0.1)
tank2.outputs = [{'tank_name':'tank', 'mass_rate':0.01, 'fluid_type':'liquid'}]

tank.get_graph().draw("test.png", prog='dot') #picture of state machine

#pprint(vars(tank))

for i in range(250):
  #  try:
        print('i ' + str(i))
        tank.do_accounting_timestep()
        tank2.do_accounting_timestep()
        if i == 150:
            tank.outputs = [{'tank_name':'tank2', 'mass_rate':0.1, 'fluid_type':'liquid'}]
            tank.pressure = ct.one_atm*2
            tank2.break_connection()

#    except Exception as e:
#        print('exception')
#        print(e)
#        break
    
df = pd.DataFrame(tank.df_list, columns = tank.df_cols)
build_bokeh_plot(df, y_scale_type = 'linear', title_text = 'tank')
df2 = pd.DataFrame(tank2.df_list, columns = tank.df_cols)
build_bokeh_plot(df2, y_scale_type = 'linear', title_text = 'tank2')
tank.update_tank_conditions(printout = True)
tank2.update_tank_conditions(printout = True)

#bug list

#fixed - mass increases over time when discharging. Think this is due to TPQ not being used right, change over to PV to control state
#need to switch to an empty tank when Cantera can't solve state (e.g. venting while empty goes out of defined T,P ranges)
#transferred mass no working right
    #the mechanics of states are working, mass goes up/down as expected when transferred without thermodynamics


#feature list

#add points to plot when vent valve opens and closes
#make time step adjustable

#%%
class NarcolepticSuperhero(object):

    # Define some states. Most of the time, narcoleptic superheroes are just like
    # everyone else. Except for...
    states = ['asleep', 'hanging out', 'hungry', 'sweaty', 'saving the world']

    def __init__(self, name):

        # No anonymous superheroes on my watch! Every narcoleptic superhero gets
        # a name. Any name at all. SleepyMan. SlumberGirl. You get the idea.
        self.name = name

        # What have we accomplished today?
        self.kittens_rescued = 0

        # Initialize the state machine
        self#.machine = Machine(model=self, states=NarcolepticSuperhero.states, initial='asleep')
        self.machine = GraphMachine(model=self, states=NarcolepticSuperhero.states, initial='asleep') #GraphMachine for making the diagram

        # Add some transitions. We could also define these using a static list of
        # dictionaries, as we did with states above, and then pass the list to
        # the Machine initializer as the transitions= argument.

        # At some point, every superhero must rise and shine.
        self.machine.add_transition(trigger='wake_up', source='asleep', dest='hanging out')

        # Superheroes need to keep in shape.
        self.machine.add_transition('work_out', 'hanging out', 'hungry')

        # Those calories won't replenish themselves!
        self.machine.add_transition('eat', 'hungry', 'hanging out')

        # Superheroes are always on call. ALWAYS. But they're not always
        # dressed in work-appropriate clothing.
        self.machine.add_transition('distress_call', '*', 'saving the world',
                         before='change_into_super_secret_costume')

        # When they get off work, they're all sweaty and disgusting. But before
        # they do anything else, they have to meticulously log their latest
        # escapades. Because the legal department says so.
        self.machine.add_transition('complete_mission', 'saving the world', 'sweaty',
                         after='update_journal')

        # Sweat is a disorder that can be remedied with water.
        # Unless you've had a particularly long day, in which case... bed time!
        self.machine.add_transition('clean_up', 'sweaty', 'asleep', conditions=['is_exhausted'])
        self.machine.add_transition('clean_up', 'sweaty', 'hanging out')

        # Our NarcolepticSuperhero can fall asleep at pretty much any time.
        self.machine.add_transition('nap', '*', 'asleep')

    def update_journal(self):
        """ Dear Diary, today I saved Mr. Whiskers. Again. """
        self.kittens_rescued += 1

    @property
    def is_exhausted(self):
        """ Basically a coin toss. """
        return random.random() < 0.5

    def change_into_super_secret_costume(self):
        print("Beauty, eh?")
        
        
batman = NarcolepticSuperhero("Batman")
batman.get_graph().draw("test.png", prog='dot')

